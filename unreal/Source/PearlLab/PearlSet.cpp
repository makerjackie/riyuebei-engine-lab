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
#include "ProceduralMeshComponent.h"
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
    auto* SeaMat=Generated<UMaterialInterface>(TEXT("M_Ocean"));
    auto* Sphere=LoadObject<UStaticMesh>(nullptr,TEXT("/Engine/BasicShapes/Sphere.Sphere"));
    if (!Sky||!Sphere||!SkyMat||!SeaMat) return false;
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

    AActor* Water=GetWorld()->SpawnActor<AActor>();
    auto* Grid=NewObject<UProceduralMeshComponent>(Water);
    Water->SetRootComponent(Grid);
    Grid->SetCanEverAffectNavigation(false);
    Grid->SetCastShadow(false);
    Grid->SetHiddenInSceneCapture(true);
    Grid->SetCollisionEnabled(ECollisionEnabled::NoCollision);
    Grid->RegisterComponent();
    Sea=UMaterialInstanceDynamic::Create(SeaMat,Grid);
    Sea->SetTextureParameterValue(TEXT("SkyPlate"),Sky);
    Sea->SetVectorParameterValue(TEXT("KeyDir"),Triplet(Shot,TEXT("sun")));
    Sea->SetVectorParameterValue(TEXT("KeyRGB"),Triplet(Shot,TEXT("sunColor")));
    Sea->SetVectorParameterValue(TEXT("Climate"),Climate());
    TArray<FVector> Points,Normals;
    TArray<int32> Tri;
    TArray<FVector2D> Coords;
    constexpr int32 Res=448;
    constexpr int32 Stride=Res+1;
    auto Span=[](double A)
    {
        // Smooth spacing change outside the foreground. The same geometry is
        // visible in every view, including the off-axis building reflections.
        const double S=FMath::Max(0.,(FMath::Abs(A)-.61)/.39);
        return (A*530.+FMath::Sign(A)*14700.*S*S*S*S)*100.;
    };
    Points.Reserve(Stride*Stride);
    Normals.Reserve(Stride*Stride);
    Coords.Reserve(Stride*Stride);
    for (int Y=0;Y<Stride;++Y)
        for (int X=0;X<Stride;++X)
        {
            const double U=double(X)/Res,V=double(Y)/Res;
            Points.Emplace(Span(U*2.-1.),Span(V*2.-1.),-235.);
            Normals.Emplace(0,0,1);
            Coords.Emplace(U,V);
            if (Y<Res&&X<Res)
            {
                int I=Y*Stride+X;
                Tri.Append({I,I+Stride,I+1,I+1,I+Stride,I+Stride+1});
            }
        }
    Grid->CreateMeshSection_LinearColor(0,Points,Tri,Normals,Coords,
        TArray<FLinearColor>(),TArray<FProcMeshTangent>(),false);
    Grid->SetMaterial(0,Sea);
    CreateReflection();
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
