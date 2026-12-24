#pragma once
#include "CoreMinimal.h"
#include "Commandlets/Commandlet.h"
#include "PearlBakeCommandlet.generated.h"

/** Imports the common right-handed stage. Run once, before launching the game. */
UCLASS()
class UPearlBakeCommandlet : public UCommandlet
{
    GENERATED_BODY()
public:
    UPearlBakeCommandlet();
    int32 Main(const FString& Params) override;
};
