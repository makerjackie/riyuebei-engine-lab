#include "PearlDirector.h"

#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "Engine/Engine.h"
#include "Engine/Scene.h"
#include "Engine/World.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformMisc.h"
#include "ImageUtils.h"
#include "ImageCore.h"
#include "InputCoreTypes.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/Paths.h"
#include "UnrealClient.h"
#if WITH_EDITOR
#include "AssetCompilingManager.h"
#include "ShaderCompiler.h"
#endif

APearlObserver::APearlObserver()
{
    bAutoManageActiveCameraTarget=false;
    bShowMouseCursor=false;
}

APearlDirector::APearlDirector()
{
    PrimaryActorTick.bCanEverTick=true;
    PrimaryActorTick.bStartWithTickEnabled=true;
    PrimaryActorTick.TickGroup=TG_PrePhysics;
    DefaultPawnClass=nullptr;
    HUDClass=nullptr;
    PlayerControllerClass=APearlObserver::StaticClass();
}

void UPearlViewport::Draw(FViewport* Surface, FCanvas* SceneCanvas)
{
    Super::Draw(Surface,SceneCanvas);
    UWorld* LevelWorld=GetWorld();
    auto* Director=LevelWorld?LevelWorld->GetAuthGameMode<APearlDirector>():nullptr;
    if (Director) Director->Record(Surface);
}

void APearlDirector::Finish(bool Success, const FString& Info)
{
    if (Stopped) return;
    Stopped=true;
    if (Success) { UE_LOG(LogTemp,Display,TEXT("PEARL_DONE %s %s"),*NameTag,*Info); }
    else { UE_LOG(LogTemp,Error,TEXT("PEARL_FAILURE %s"),*Info); }
    FPlatformMisc::RequestExitWithStatus(false,Success?0:1);
}

void APearlDirector::BeginPlay()
{
    Super::BeginPlay();
    const TCHAR* Args=FCommandLine::Get();
    const auto Layout=Pearl::ReadJson(Pearl::StagePath()/TEXT("scene.json"));
    const auto Programme=Pearl::ReadJson(Pearl::StagePath()/TEXT("shots.json"));
    if (!Layout||!Programme) { Finish(false,TEXT("Stage or rails absent")); return; }
    NameTag=TEXT("bay");
    FParse::Value(Args,TEXT("PearlShot="),NameTag);
    FParse::Value(Args,TEXT("PearlOut="),Output);
    FParse::Value(Args,TEXT("PearlEV="),Bias);
    for (const auto& View : Programme->GetArrayField(TEXT("shots")))
        if (View->AsObject()->GetStringField(TEXT("id"))==NameTag) Shot=View->AsObject();
    if (!Shot) { Finish(false,TEXT("Unknown shot: ")+NameTag); return; }

    const int32 Count=Shot->GetArrayField(TEXT("frames")).Num();
    Frame=0;End=Count;
    FParse::Value(Args,TEXT("PearlFirst="),Frame);
    FParse::Value(Args,TEXT("PearlEnd="),End);
    Warmup=42;
    FParse::Value(Args,TEXT("PearlWarmup="),Warmup);
    if (Frame<0||End>Count||End<=Frame||Warmup<0)
    {
        Finish(false,TEXT("Expected 0 <= first < end <= frame count and nonnegative warmup"));
        return;
    }
    Remaining=Warmup;
    if (!Output.IsEmpty())
    {
        Output=FPaths::ConvertRelativePathToFull(Output);
        if (!IFileManager::Get().MakeDirectory(*Output,true))
        {
            Finish(false,TEXT("Cannot open capture directory")); return;
        }
        FApp::SetUseFixedTimeStep(true);
        FApp::SetFixedDeltaTime(1./30.);
    }
    APlayerController* PC=GetWorld()->GetFirstPlayerController();
    if (!PC) { Finish(false,TEXT("No local camera controller")); return; }
    Eye=GetWorld()->SpawnActor<ACameraActor>();
    auto* Camera=Eye->GetCameraComponent();
    Camera->bConstrainAspectRatio=false;
    Camera->SetAspectRatio(16.f/9.f);
    Camera->PostProcessBlendWeight=1;
    auto& Look=Camera->PostProcessSettings;
    Look.bOverride_AutoExposureMethod=true;
    Look.AutoExposureMethod=AEM_Manual;
    Look.bOverride_AutoExposureApplyPhysicalCameraExposure=true;
    Look.AutoExposureApplyPhysicalCameraExposure=false;
    Look.bOverride_AutoExposureBias=true;
    const double Elevation=Pearl::Vec(Shot,TEXT("sun")).Y;
    const float Night=Climate().R;
    Look.AutoExposureBias=Bias-.27f*(1.f-Night)+.17f*Night;
    Look.bOverride_ColorContrast=true;
    Look.ColorContrast=FVector4(1.,1.,1.,1.025-.04*Night);
    Look.bOverride_ColorSaturation=true;
    Look.ColorSaturation=FVector4(1.,1.,1.,1.035);
    Look.bOverride_ColorGain=true;
    Look.ColorGain=FVector4(1.,1.,1.+.072*FMath::Clamp(Elevation+.18,0.,1.),1.);
    Look.bOverride_LumenSceneLightingQuality=true;
    Look.LumenSceneLightingQuality=1.65f;
    Look.bOverride_LumenFinalGatherQuality=true;
    Look.LumenFinalGatherQuality=2.f;
    Look.bOverride_BloomIntensity=true;
    Look.BloomIntensity=.25f;
    Look.bOverride_BloomThreshold=true;
    Look.BloomThreshold=.96f;
    Look.bOverride_MotionBlurAmount=true;
    Look.MotionBlurAmount=0;
    Look.bOverride_LensFlareIntensity=true;
    Look.LensFlareIntensity=0;
    Look.bOverride_VignetteIntensity=true;
    Look.VignetteIntensity=.075f;
    Look.bOverride_DynamicGlobalIlluminationMethod=true;
    Look.DynamicGlobalIlluminationMethod=EDynamicGlobalIlluminationMethod::Lumen;
    Look.bOverride_ReflectionMethod=true;
    Look.ReflectionMethod=EReflectionMethod::Lumen;
    SetView(Frame);
    PC->SetViewTarget(Eye);
    if (!PlaceMeshes(Layout)||!PlaceSeaAndSky())
    {
        Finish(false,TEXT("Missing generated content. Run -run=PearlBake first."));return;
    }
    Light();
    SetView(Frame);
    PC->SetViewTarget(Eye);
#if WITH_EDITOR
    FAssetCompilingManager::Get().FinishAllCompilation();
    if (GShaderCompilingManager) GShaderCompilingManager->FinishAllCompilation();
#endif
    Preload=6;
    Ready=true;
    UE_LOG(LogTemp,Display,TEXT("PEARL_READY %s [%d,%d), %d warmup, EV %.3f"),*NameTag,Frame,End,Warmup,Bias);
}

FLinearColor APearlDirector::Climate() const
{
    return FLinearColor(Shot->GetNumberField(TEXT("night")),0.f,Shot->GetNumberField(TEXT("skyGain")),1.f);
}

static float HorizontalFov(float Vertical)
{
    return FMath::RadiansToDegrees(2.f*FMath::Atan((16.f/9.f)*FMath::Tan(FMath::DegreesToRadians(Vertical)*.5f)));
}

void APearlDirector::SetView(int32 Index)
{
    const auto& Pose=Shot->GetArrayField(TEXT("frames"))[Index]->AsObject();
    const auto At=Pearl::World(Pearl::Vec(Pose,TEXT("eye")));
    const auto Target=Pearl::World(Pearl::Vec(Pose,TEXT("target")));
    FovY=Pose->GetNumberField(TEXT("vfov"));
    Eye->SetActorLocationAndRotation(At,(Target-At).Rotation());
    Eye->GetCameraComponent()->SetFieldOfView(HorizontalFov(FovY));
    if (Dome) Dome->SetActorLocation(At);
    if (Sea)
    {
        FLinearColor State=Climate();
        State.G=Pose->GetNumberField(TEXT("time"));
        Sea->SetVectorParameterValue(TEXT("Climate"),State);
    }
    Reflect();
    Posed=Index;
}

void APearlDirector::Pilot(float Dt)
{
    auto* PC=GetWorld()->GetFirstPlayerController();
    if (!PC) return;
    if (PC->WasInputKeyJustPressed(EKeys::Escape)) { Finish(true,TEXT("preview closed")); return; }
    if (PC->WasInputKeyJustPressed(EKeys::R))
    {
        Inspect=false; Frame=0; PreviewTime=0;
    }
    if (PC->WasInputKeyJustPressed(EKeys::SpaceBar)) Inspect=!Inspect;
    const auto Axis=[PC](FKey Pos,FKey Neg) {return int32(PC->IsInputKeyDown(Pos))-int32(PC->IsInputKeyDown(Neg));};
    const FVector Move(Axis(EKeys::W,EKeys::S),Axis(EKeys::D,EKeys::A),Axis(EKeys::E,EKeys::Q));
    if (PC->IsInputKeyDown(EKeys::RightMouseButton)||!Move.IsNearlyZero()) Inspect=true;
    if (!Inspect)
    {
        PreviewTime+=FMath::Min(.1f,Dt);
        Frame=int32(PreviewTime*30.)%End;
        SetView(Frame);return;
    }
    FRotator Rot=Eye->GetActorRotation();
    float Dx=0,Dy=0;
    if (PC->IsInputKeyDown(EKeys::RightMouseButton))
    {
        PC->GetInputMouseDelta(Dx,Dy);
        Rot.Yaw+=Dx*.195f;
        Rot.Pitch=FMath::Clamp(Rot.Pitch+Dy*.195,-89.,89.);
    }
    FovY=FMath::Clamp(FovY-PC->GetInputAnalogKeyState(EKeys::MouseWheelAxis)*3.f,18.f,90.f);
    const double Speed=PC->IsInputKeyDown(EKeys::LeftShift)?5200.:1180.;
    FVector P=Eye->GetActorLocation()+Rot.RotateVector(Move.GetClampedToMaxSize(1.))*Speed*FMath::Min(Dt,.11f);
    P.Z=FMath::Max(P.Z,-180.);
    Eye->SetActorLocationAndRotation(P,Rot);
    Eye->GetCameraComponent()->SetFieldOfView(HorizontalFov(FovY));
    Dome->SetActorLocation(P);
    FLinearColor State=Climate();
    State.G=GetWorld()->GetTimeSeconds();
    Sea->SetVectorParameterValue(TEXT("Climate"),State);
    Reflect();
}

void APearlDirector::Tick(float DeltaSeconds)
{
    Super::Tick(DeltaSeconds);
    if (!Ready||Stopped) return;
    if (Output.IsEmpty()) Pilot(DeltaSeconds);
    else if (Frame<End) SetView(Frame);
}

void APearlDirector::Record(FViewport* Viewport)
{
    if (Output.IsEmpty()||!Ready||Stopped||Posed!=Frame||Frame>=End) return;
    if (Preload>0)
    {
        if (--Preload==0)
        {
#if WITH_EDITOR
            FAssetCompilingManager::Get().FinishAllCompilation();
            if (GShaderCompilingManager) GShaderCompilingManager->FinishAllCompilation();
#endif
            FlushRenderingCommands();
        }
        return;
    }
    if (Remaining>0) { --Remaining; return; }
    const FIntPoint Size=Viewport->GetSizeXY();
    TArray<FColor> Pixels;
    if (Size!=FIntPoint(1280,720) || !GetViewportScreenShot(Viewport,Pixels) || Pixels.Num()!=Size.X*Size.Y)
    {
        Finish(false,FString::Printf(TEXT("Viewport read failed at %d x %d"),Size.X,Size.Y));return;
    }
    for (auto& Pixel:Pixels) Pixel.A=255;
    const FString Path=Output/FString::Printf(TEXT("%05d.png"),Frame);
    const FImageView View(Pixels.GetData(),Size.X,Size.Y);
    if (!FImageUtils::SaveImageByExtension(*Path,View))
    {
        Finish(false,TEXT("Cannot write ")+Path);return;
    }
    const auto* PC=GetWorld()->GetFirstPlayerController();
    const auto* Lens=PC?PC->PlayerCameraManager.Get():nullptr;
    const double Miss=Lens?FVector::Distance(Lens->GetCameraLocation(),Eye->GetActorLocation()):-1.;
    UE_LOG(LogTemp,Display,TEXT("PEARL_FRAME %d locationErrorCm=%.5f HFOV=%.4f"),Frame,Miss,Lens?Lens->GetFOVAngle():0.f);
    if (++Frame>=End) Finish(true,TEXT("capture closed"));
}
