#include "PearlDirector.h"

#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Engine/World.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/CommandLine.h"

// Lumen uses a different composite pass from the engine's planar actor.
// Render a second, mirrored view of the actual scene. The water shader
// projects its world-space reflectance lobe into this overscanned view.
void APearlDirector::CreateReflection()
{
    if (FParse::Param(FCommandLine::Get(),TEXT("PearlSkipBasin"))) return;
    auto* Plane=GetWorld()->SpawnActor<AActor>();
    Basin=NewObject<USceneCaptureComponent2D>(Plane);
    Plane->SetRootComponent(Basin);
    auto* Image=NewObject<UTextureRenderTarget2D>(Basin);
    Image->ClearColor=FLinearColor::Black;
    Image->bAutoGenerateMips=true;
    Image->Filter=TF_Trilinear;
    Image->AddressX=TA_Clamp;
    Image->AddressY=TA_Clamp;
    // The mirror overscans the main frustum by 19%. Compensate for this
    // before mip filtering the glancing reflected city and its lights.
    Image->InitCustomFormat(1536,864,PF_FloatRGBA,true);
    Image->UpdateResourceImmediate(true);
    Basin->TextureTarget=Image;
    Basin->CaptureSource=SCS_SceneColorHDRNoAlpha;
    Basin->bUseRayTracingIfEnabled=false;
    Basin->bCaptureEveryFrame=true;
    Basin->bCaptureOnMovement=false;
    Basin->bAlwaysPersistRenderingState=true;
    Basin->bEnableClipPlane=true;
    Basin->ClipPlaneBase=FVector(0,0,-242);
    Basin->ClipPlaneNormal=FVector(0,0,1);
    Basin->ShowFlags.SetMotionBlur(false);
    Basin->ShowFlags.SetTemporalAA(false);
    Basin->ShowFlags.SetScreenSpaceReflections(false);
    Basin->ShowFlags.SetVolumetricFog(false);
    Basin->ShowFlags.SetDynamicShadows(false);
    Basin->ShowFlags.SetAmbientOcclusion(false);
    Basin->RegisterComponent();
    Sea->SetTextureParameterValue(TEXT("Harbour"),Image);
}

void APearlDirector::Reflect()
{
    if (!Basin) return;
    FVector Place=Eye->GetActorLocation();
    FRotator Aim=Eye->GetActorRotation();
    Place.Z=-470.-Place.Z;
    // Capture upside down. Its world-space up basis is the negative of
    // the original eye's up vector mirrored through the water plane.
    Aim.Pitch=-Aim.Pitch;
    Aim.Roll=-Aim.Roll;
    Basin->SetWorldLocationAndRotation(Place,Aim);
    const double Extent=1.19*FMath::Tan(FMath::DegreesToRadians(FovY*.5));
    Basin->FOVAngle=2.*FMath::RadiansToDegrees(FMath::Atan(Extent*16./9.));
    auto Axis=[this](const TCHAR* Key,const FVector& V)
    {
        Sea->SetVectorParameterValue(Key,FLinearColor(V.X,V.Y,V.Z));
    };
    Axis(TEXT("PortAxis"),Eye->GetActorForwardVector());
    Axis(TEXT("PortSide"),Eye->GetActorRightVector()*(.5/Extent*9./16.));
    Axis(TEXT("PortUp"),Eye->GetActorUpVector()*(.5/Extent));
}
