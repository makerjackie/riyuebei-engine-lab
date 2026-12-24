#pragma once

#include "CoreMinimal.h"
#include "Dom/JsonObject.h"

/** The exchange format is right handed in metres. Unreal is Z-up in centimetres. */
namespace Pearl
{
    using FRow = TSharedPtr<FJsonObject>;
    inline FVector World(const FVector& M) { return FVector(-M.Z, M.X, M.Y) * 100.; }
    inline FVector3f Normal(const FVector3f& V) { return FVector3f(-V.Z, V.X, V.Y); }

    PEARLLAB_API FString StagePath();
    PEARLLAB_API FRow ReadJson(const FString& File);
    PEARLLAB_API FVector Vec(const FRow& Row, const TCHAR* Name);
    PEARLLAB_API FString Asset(const FString& Name);
    PEARLLAB_API FString Surface(const FRow& Row);
    PEARLLAB_API FString ImageName(const FString& Path);

    struct FBatch
    {
        FString Name;
        bool Cast = true;
        int32 Triangles = 0;
        TArray<FRow> Items;
    };

    /** Spatial chunks share geometry, but each section keeps its own material slot. */
    PEARLLAB_API bool Groups(const FRow& Scene, TArray<FBatch>& Batches);
}
