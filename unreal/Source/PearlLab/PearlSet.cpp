#include "PearlDirector.h"

#include "Camera/CameraActor.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/SpotLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/ExponentialHeightFog.h"
#include "Engine/SkyLight.h"
#include "Engine/SpotLight.h"
#include "Engine/StaticMesh.h"
#include "Engine/StaticMeshActor.h"
#include "Engine/Texture2D.h"
#include "Engine/World.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "EngineUtils.h"
#include "WaterBodyOceanActor.h"
#include "WaterBodyComponent.h"
#include "WaterSubsystem.h"
#include "HAL/IConsoleManager.h"
#include "Misc/CommandLine.h"
#include "Misc/Paths.h"
#include "WaterWaves.h"
#include "StageData.h"

namespace
{
template<class T> T* Generated(const FString& Name)
{
    const FString Ref=Pearl::Asset(Name)+TEXT(".")+Name;
    auto* Obj=LoadObject<T>(nullptr,*Ref);
    if (!Obj) UE_LOG(LogTemp,Error,TEXT("Missing asset %s"),*Ref);
    return Obj;
}

FLinearColor Triplet(const Pearl::FRow& Row,const TCHAR* Key)
{
    const auto V=Pearl::Vec(Row,Key);
    return FLinearColor(V.X,V.Y,V.Z);
}

// Match the sky dome's lower edge and the fog instead of setting two
// unrelated colours. Above the horizon keep the supplied HDR radiance.
FLinearColor Horizon(const Pearl::FRow& Row)
{
    const float Night=Row->GetNumberField(TEXT("night"));
    const float Gain=.58f-.22f*Night+.39f*FMath::SmoothStep(.78f,1.f,Night);
    return Triplet(Row,TEXT("haze"))*Gain;
}

AStaticMeshActor* CreateShell(UWorld* World,UStaticMesh* Mesh,bool Shadows,bool Dynamic=false)
{
    AStaticMeshActor* Actor=World->SpawnActor<AStaticMeshActor>();
    Actor->SetMobility(EComponentMobility::Movable);
    auto* Component=Actor->GetStaticMeshComponent();
    Component->SetCollisionEnabled(ECollisionEnabled::NoCollision);
    Component->SetCanEverAffectNavigation(false);
    Component->SetStaticMesh(Mesh);
    Component->SetCastShadow(Shadows);
    Component->SetReceivesDecals(false);
    if (!Dynamic) Actor->SetMobility(EComponentMobility::Static);
    return Actor;
}
}

bool APearlDirector::PlaceMeshes(const Pearl::FRow& Layout)
{
    TArray<Pearl::FBatch> Batches;
    if (!Pearl::Groups(Layout,Batches)) return false;
    TMap<FString,UTexture2D*> Maps;
    TMap<FString,UMaterialInterface*> Masters;
    for (const auto& Block : Batches)
    {
        UStaticMesh* Mesh=Generated<UStaticMesh>(Block.Name);
        if (!Mesh) return false;
        AStaticMeshActor* Actor=CreateShell(GetWorld(),Mesh,Block.Cast);
        auto* Component=Actor->GetStaticMeshComponent();
        for (const auto& Part : Block.Items)
        {
            const auto Key=Part->GetIntegerField(TEXT("id"));
            const auto Layer=Part->GetIntegerField(TEXT("fx"));
            const auto Slot=Mesh->GetMaterialIndex(FName(*FString::Printf(TEXT("P_%d"),Key)));
            if (Slot==INDEX_NONE) { UE_LOG(LogTemp,Error,TEXT("No slot %d in %s"),Key,*Block.Name);return false; }
            const FString Surface=Pearl::Surface(Part);
            auto*& Parent=Masters.FindOrAdd(Surface);
            if (!Parent) Parent=Generated<UMaterialInterface>(Surface);
            if (!Parent) return false;
            auto* Mat=UMaterialInstanceDynamic::Create(Parent,Component);
            const FColor Tint=FColor::FromHex(Part->GetStringField(TEXT("tint")));
            Mat->SetVectorParameterValue(TEXT("Tint"),FLinearColor::FromSRGBColor(Tint));
            Mat->SetVectorParameterValue(TEXT("Climate"),Climate());
            Mat->SetVectorParameterValue(TEXT("Properties"),FLinearColor(
                Part->GetNumberField(TEXT("metal")),Part->GetNumberField(TEXT("rough")),Layer));
            Mat->SetVectorParameterValue(TEXT("Sheet"),FLinearColor(
                Part->GetNumberField(TEXT("opacity")),Part->GetNumberField(TEXT("cutoff")),Key));
            Mat->SetVectorParameterValue(TEXT("LightTint"),Triplet(Part,TEXT("emission")));
            const FString Map=Part->GetStringField(TEXT("map"));
            if (!Map.IsEmpty())
            {
                auto*& Texture=Maps.FindOrAdd(Map);
                if (!Texture) Texture=Generated<UTexture2D>(Pearl::ImageName(Map));
                if (!Texture) return false;
                Mat->SetTextureParameterValue(TEXT("Atlas"),Texture);
            }
            Component->SetMaterial(Slot,Mat);
        }
    }
    UE_LOG(LogTemp,Display,TEXT("PEARL_SCENE %d static blocks, %d textures"),Batches.Num(),Maps.Num());
    return true;
}

bool APearlDirector::PlaceSeaAndSky()
{
    using namespace Pearl;
    Sky=Generated<UTexture2D>(ImageName(Shot->GetStringField(TEXT("sky"))));
    auto* SkyMat=Generated<UMaterialInterface>(TEXT("M_Sky"));
    auto* Sphere=LoadObject<UStaticMesh>(nullptr,TEXT("/Engine/BasicShapes/Sphere.Sphere"));
    if (!Sky||!Sphere||!SkyMat) return false;
    AStaticMeshActor* SphereActor=CreateShell(GetWorld(),Sphere,false,true);
    Dome=SphereActor;
    Dome->SetActorLocation(Eye->GetActorLocation());
    Dome->SetActorScale3D(FVector(43400.));
    auto* Cloud=UMaterialInstanceDynamic::Create(SkyMat,Dome);
    Cloud->SetVectorParameterValue(TEXT("Skyline"),Horizon(Shot));
    Cloud->SetVectorParameterValue(TEXT("Climate"),Climate());
    Cloud->SetTextureParameterValue(TEXT("SkyPlate"),Sky);
    SphereActor->GetStaticMeshComponent()->SetMaterial(0,Cloud);
    SphereActor->GetStaticMeshComponent()->SetAffectDistanceFieldLighting(false);

    Sea=GetWorld()->GetSubsystem<UWaterSubsystem>();
    TActorIterator<AWaterBodyOcean> Ocean(GetWorld());
    if (!Sea||!Ocean) return false;
    auto* Body=Ocean->GetWaterBodyComponent();
    if (!Body||!Body->GetWaterZone()||!Body->GetWaterMaterial()||!Ocean->GetWaterWaves()) return false;
    // Tune the plugin instance for a breezy shore, keeping the installed
    // material, its normal maps and the engine's reflection pass intact.
    auto* Surface=Body->GetWaterMaterialInstance();
    if (!Surface) return false;
    // Test presets change only built-in controls. They never replace a shader.
    FString Preset;
    FParse::Value(FCommandLine::Get(),TEXT("PearlPreset="),Preset);
    Pearl::FRow Values;
    if (!Preset.IsEmpty())
    {
        const auto Tests=Pearl::ReadJson(FPaths::ProjectConfigDir()/TEXT("OceanTests.json"));
        if (!Tests || !Tests->HasTypedField<EJson::Object>(Preset)) return false;
        Values=Tests->GetObjectField(Preset);
    }
    // A named trial is a delta from v3. The shipping build needs no external JSON.
    const bool Trial=Values.IsValid();
    TSet<FString> Applied;
    const auto Pick=[&Values,&Applied](const TCHAR* Name,float Fallback)
    {
        double Value;
        if (!Values || !Values->TryGetNumberField(Name,Value)) return Fallback;
        Applied.Add(Name);
        return float(Value);
    };
    auto Configure=[&Pick](const TCHAR* Name,int32 Fallback)
    {
        auto* Var=IConsoleManager::Get().FindConsoleVariable(Name);
        if (!Var) return false;
        const int32 Want=int32(Pick(Name,float(Fallback)));
        Var->Set(Want,ECVF_SetByCommandline);
        UE_LOG(LogTemp,Display,TEXT("PEARL_CVAR %s=%d"),Name,Var->GetInt());
        return Want==Var->GetInt();
    };
    if (!Configure(TEXT("r.Water.SingleLayer.Reflection"),Trial ? 3 : 1)
        || !Configure(TEXT("r.Water.SingleLayer.Reflection.DownsampleFactor"),1)
        || !Configure(TEXT("r.Water.SingleLayer.Reflection.Denoising"),0)
        || !Configure(TEXT("r.Water.SingleLayer.Reflection.ScreenSpaceReconstruction"),0)) return false;
    bool Valid=true;
    const auto Set=[&Surface,&Pick,&Valid](const TCHAR* Name,float Value)
    {
        float Native=0,Actual=0;
        const FMaterialParameterInfo Parameter(Name);
        if (!Surface->GetScalarParameterValue(Parameter,Native))
        {
            UE_LOG(LogTemp,Error,TEXT("PEARL_UNAVAILABLE %s"),Name);
            Valid=false;
            return;
        }
        const float Want=Pick(Name,Value);
        Surface->SetScalarParameterValue(FName(Name),Want);
        Valid &= Surface->GetScalarParameterValue(Parameter,Actual) && FMath::IsNearlyEqual(Actual,Want);
        UE_LOG(LogTemp,Display,TEXT("PEARL_SCALAR %s=%.6f default=%.6f"),Name,Actual,Native);
    };
    const float Dark=FMath::SmoothStep(.8f,1.f,Climate().R);
    Set(TEXT("Water Roughness"),.095f);
    Set(TEXT("Water Fresnel Roughness"),.165f);
    Set(TEXT("Default Near Water Scale"),Trial ? 168.f : 512.f);
    Set(TEXT("Default Near Normal Strength"),Trial ? 1.05f : .64f);
    Set(TEXT("Default Distant Water Scale"),FMath::Lerp(Trial ? 1550.f : 1650.f,3680.f,Dark));
    Set(TEXT("Default Distant Normal Strength"),FMath::Lerp(Trial ? .40f : .245f,Trial ? .115f : .064f,Dark));
    Set(TEXT("Default Distant Normal StrengthB"),FMath::Lerp(Trial ? .33f : .20f,Trial ? .105f : .054f,Dark));
    Set(TEXT("Water Distant Normal Offset"),Trial ? 5000.f : 24000.f);
    Set(TEXT("Water Distant Normal Length"),Trial ? 10000.f : 25000.f);
    if (!Valid || (Trial && Applied.Num()!=Values->Values.Num()))
    {
        UE_LOG(LogTemp,Error,TEXT("Water setting unavailable, unknown or did not take effect"));
        return false;
    }
    UE_LOG(LogTemp,Display,TEXT("PEARL_OCEAN %s %s"),
        *Body->GetWaterMaterial()->GetPathName(),*Ocean->GetWaterWaves()->GetClass()->GetName());
    return true;
}

void APearlDirector::Light()
{
    const auto Toward=Pearl::World(Pearl::Vec(Shot,TEXT("sun"))).GetSafeNormal();
    const auto RGB=Triplet(Shot,TEXT("sunColor"));
    // Keep alpha out of peak irradiance. The light property stores its
    // colour in sRGB, whereas the rail supplies linear RGB.
    const float Gain=FMath::Max(.0001f,FMath::Max3(RGB.R,RGB.G,RGB.B));
    const float Level=Climate().R;
    auto* Key=GetWorld()->SpawnActor<ADirectionalLight>();
    Key->GetRootComponent()->SetMobility(EComponentMobility::Movable);
    Key->SetActorRotation((-Toward).Rotation());
    auto* Light=CastChecked<UDirectionalLightComponent>(Key->GetLightComponent());
    Light->SetAtmosphereSunLight(false);
    Light->SetLightColor(FLinearColor(RGB.R/Gain,RGB.G/Gain,RGB.B/Gain),true);
    Light->SetIntensity(Gain*UE_PI);
    Light->SetDynamicShadowDistanceMovableLight(82000.f);
    Light->SetDynamicShadowCascades(4);
    Light->SetLightSourceAngle(.545f);
    auto* Surround=GetWorld()->SpawnActor<ASkyLight>();
    auto* Capture=Surround->GetLightComponent();
    Capture->SetMobility(EComponentMobility::Movable);
    const float HighSun=FMath::SmoothStep(.12f,.74f,float(Toward.Z));
    Capture->SetIntensity(1.22f-.33f*HighSun+.14f*Level);
    Capture->SkyDistanceThreshold=1600000.f;
    Capture->SetLowerHemisphereColor(Triplet(Shot,TEXT("haze"))*(.076f+.104f*Level));
    Capture->RecaptureSky();

    auto* Fog=GetWorld()->SpawnActor<AExponentialHeightFog>()->GetComponent();
    Fog->SetMobility(EComponentMobility::Movable);
    Fog->SetFogInscatteringColor(Horizon(Shot));
    Fog->SetStartDistance(5000.f);
    Fog->SetFogDensity(Shot->GetNumberField(TEXT("fog"))*12.98f);
    Fog->SetFogHeightFalloff(.024f);
    Fog->SetFogMaxOpacity(.88f);
    Fog->SetFogCutoffDistance(1700000.f);

    if (Level<=.001f) return;
    auto Spot=[this,Level](FVector At,FVector Focus,float Cd, float Reach, float Angle, FLinearColor Colour)
    {
        auto* Lamp=GetWorld()->SpawnActor<ASpotLight>();
        auto* Cone=CastChecked<USpotLightComponent>(Lamp->GetLightComponent());
        Cone->SetMobility(EComponentMobility::Movable);
        Lamp->SetActorLocationAndRotation(Pearl::World(At),Pearl::World(Focus-At).Rotation());
        Cone->SetCastShadows(false);
        Cone->SetIntensityUnits(ELightUnits::Candelas);
        Cone->SetIntensity(Cd*Level);
        Cone->SetSourceRadius(26.f);
        Cone->SetSourceLength(95.f);
        Cone->SetLightColor(Colour,false);
        Cone->SetAttenuationRadius(Reach*100.f);
        Cone->SetInnerConeAngle(Angle*.23f);
        Cone->SetOuterConeAngle(Angle);
    };
    const FLinearColor Warm(1.f,.672f,.384f);
    for (int I=-2;I<=2;++I)
    {
        double X=I*6.55;
        Spot({X,5.83,69.2},{X,0,74.5},45.f,19,63.f,Warm);
    }
    // Window wash near the return of the public gallery.
    for (int Side : {-1,1})
        for (int Bay=0; Bay<5; ++Bay)
        {
            double X=Side*(17.5+Bay*9.1);
            Spot({X,4.1,70.-.16*FMath::Abs(X)},{X,.04,73.-.16*FMath::Abs(X)},14,10,72,Warm);
        }
    for (int I=0;I<5;++I)
    {
        double Z=32.+I*6.9;
        Spot({.0,7.2,Z},{.0,0,Z},21.f,15,69.f,Warm);
    }
}
