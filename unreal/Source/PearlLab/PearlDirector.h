#pragma once

#include "CoreMinimal.h"
#include "Engine/GameViewportClient.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/PlayerController.h"
#include "StageData.h"
#include "PearlDirector.generated.h"

class ACameraActor;
class UMaterialInstanceDynamic;
class USceneCaptureComponent2D;

UCLASS()
class APearlObserver : public APlayerController
{
    GENERATED_BODY()
public:
    APearlObserver();
};

/** Read the game viewport, so SSR, TSR, exposure and shadows are identical
 * to the view being piloted. No editor or second camera in the capture path. */
UCLASS()
class UPearlViewport : public UGameViewportClient
{
    GENERATED_BODY()
public:
    void Draw(FViewport* Surface, FCanvas* SceneCanvas) override;
};

UCLASS()
class APearlDirector : public AGameModeBase
{
    GENERATED_BODY()
public:
    APearlDirector();
    void BeginPlay() override;
    void Tick(float DeltaSeconds) override;
    void Record(FViewport* Viewport);

private:
    UPROPERTY() TObjectPtr<ACameraActor> Eye;
    UPROPERTY() TObjectPtr<AActor> Dome;
    UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> Sea;
    UPROPERTY() TObjectPtr<UTexture2D> Sky;
    UPROPERTY() TObjectPtr<USceneCaptureComponent2D> Basin;
    Pearl::FRow Shot;
    FString NameTag;
    FString Output;
    int32 Frame=0, End=0, Warmup=0, Remaining=0, Posed=-1, Preload=0;
    bool Ready=false, Inspect=false, Stopped=false;
    float FovY=40, Bias=0;
    double PreviewTime=0;
    bool PlaceMeshes(const Pearl::FRow& Layout);
    bool PlaceSeaAndSky();
    void Light();
    void CreateReflection();
    void Reflect();
    void SetView(int32 Index);
    void Pilot(float Dt);
    FLinearColor Climate() const;
    void Finish(bool Success, const FString& Info);
};
