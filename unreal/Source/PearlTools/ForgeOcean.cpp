#include "Forge.h"

#include "Components/StaticMeshComponent.h"
#include "Engine/World.h"
#include "FileHelpers.h"
#include "GerstnerWaterWaves.h"
#include "Materials/MaterialInterface.h"
#include "Misc/App.h"
#include "WaterBodyOceanActor.h"
#include "WaterBodyOceanComponent.h"
#include "WaterMeshComponent.h"
#include "WaterRuntimeSettings.h"
#include "WaterZoneActor.h"

namespace Pearl::Forge
{
// Bake in an editor world. The Water plugin builds its water-info mesh
// during editing and serializes it with the zone for cooked games.
bool Ocean()
{
    if (!FApp::CanEverRender())
    {
        UE_LOG(LogTemp,Error,TEXT("Ocean bake needs -AllowCommandletRendering without -nullrhi."));
        return false;
    }
    UWorld* World=UEditorLoadingAndSavingUtils::NewBlankMap(false);
    auto* Surface=LoadObject<UMaterialInterface>(nullptr,
        TEXT("/Water/Materials/WaterSurface/Water_Material_Ocean.Water_Material_Ocean"));
    auto* Far=LoadObject<UMaterialInterface>(nullptr,
        TEXT("/Water/Materials/WaterSurface/Water_FarMesh.Water_FarMesh"));
    auto* Info=GetDefault<UWaterRuntimeSettings>()->GetDefaultWaterInfoMaterial();
    if (!World||!Surface||!Far||!Info) return false;
    // The default small island spline is inside the solid opera plaza.
    const FVector Origin(0.,0.,-235.);
    auto* Zone=World->SpawnActor<AWaterZone>(Origin,FRotator::ZeroRotator);
    if (!Zone) return false;
    Zone->SetZoneExtent(FVector2D(409600.,409600.));
    Zone->SetRenderTargetResolution(FIntPoint(1024,1024));
    Zone->GetWaterMeshComponent()->SetTileSize(1600.f);
    Zone->GetWaterMeshComponent()->FarDistanceMeshExtent=1500000.f;
    Zone->SetFarMeshMaterial(Far);

    auto* Ocean=World->SpawnActor<AWaterBodyOcean>(Origin,FRotator::ZeroRotator);
    if (!Ocean) return false;
    auto* Body=CastChecked<UWaterBodyOceanComponent>(Ocean->GetWaterBodyComponent());
    Body->SetWaterZoneOverride(TSoftObjectPtr<AWaterZone>(Zone));
    Body->SetWaterMaterial(Surface);
    Body->SetWaterInfoMaterial(Info);
    Body->SetOceanExtent(Zone->GetZoneExtent());

    // Use the plugin's built-in Simple generator with a sheltered bay
    // preset (length and amplitude in cm). No custom waves or shader.
    auto* Waves=NewObject<UGerstnerWaterWaves>(Ocean);
    auto* Wind=NewObject<UGerstnerWaterWaveGeneratorSimple>(Waves);
    Wind->Seed=17;
    Wind->NumWaves=24;
    Wind->MinWavelength=240.f;
    Wind->MaxWavelength=1260.f;
    Wind->MinAmplitude=.22f;
    Wind->MaxAmplitude=2.7f;
    // Keep the combined horizontal excursion of overlapping waves modest.
    Wind->SmallWaveSteepness=.04f;
    Wind->LargeWaveSteepness=.025f;
    Wind->WindAngleDeg=-125.f;
    Wind->DirectionAngularSpreadDeg=42.f;
    Wind->Randomness=.32f;
    Waves->GerstnerWaveGenerator=Wind;
    Waves->RecomputeWaves(false);
    Ocean->SetWaterWaves(Waves);
    FOnWaterBodyChangedParams Change;
    Change.bShapeOrPositionChanged=true;
    Change.bUserTriggered=true;
    Body->OnWaterBodyChanged(Change);
    if (Body->GetWaterZone()!=Zone) return false;
    // The info component class is private to Water. Inspect the public
    // mesh components to catch a missing bake without using private headers.
    TInlineComponentArray<UStaticMeshComponent*> Meshes(Ocean);
    if (!Meshes.ContainsByPredicate([](const UStaticMeshComponent* Mesh)
        { return Mesh->GetStaticMesh()!=nullptr; }))
    {
        UE_LOG(LogTemp,Error,TEXT("Ocean geometry missing. Check water zone and spline."));
        return false;
    }
    return UEditorLoadingAndSavingUtils::SaveMap(World,TEXT("/Game/Generated/Harbour"));
}
}
