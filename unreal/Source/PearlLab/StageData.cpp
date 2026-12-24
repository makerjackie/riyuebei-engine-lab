#include "StageData.h"

#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

namespace Pearl
{
FString StagePath()
{
    FString Path;
    if (!FParse::Value(FCommandLine::Get(), TEXT("PearlStage="), Path))
        Path = FPaths::ProjectDir() / TEXT("../stage");
    FPaths::NormalizeDirectoryName(Path);
    return FPaths::ConvertRelativePathToFull(Path);
}

FRow ReadJson(const FString& File)
{
    FString Source;
    if (!FFileHelper::LoadFileToString(Source, *File))
    {
        UE_LOG(LogTemp, Error, TEXT("Missing stage file %s. Run tools/prepare.py first."), *File);
        return nullptr;
    }
    FRow Doc;
    auto Reader = TJsonReaderFactory<>::Create(Source);
    if (!FJsonSerializer::Deserialize(Reader, Doc) || !Doc.IsValid() || Doc->GetIntegerField(TEXT("version")) != 1)
    {
        UE_LOG(LogTemp, Error, TEXT("Invalid v1 JSON document %s"), *File);
        return nullptr;
    }
    return Doc;
}

FVector Vec(const FRow& Row, const TCHAR* Name)
{
    const auto& C = Row->GetArrayField(Name);
    if (C.Num() != 3) return FVector::ZeroVector;
    return FVector(C[0]->AsNumber(), C[1]->AsNumber(), C[2]->AsNumber());
}

FString Asset(const FString& Name)
{
    return TEXT("/Game/Generated/") + Name;
}

FString ImageName(const FString& Path)
{
    return TEXT("T_") + FPaths::GetBaseFilename(Path);
}

FString Surface(const FRow& Row)
{
    if (Row->GetNumberField(TEXT("cutoff")) > .001) return TEXT("M_Mask");
    if (Row->GetNumberField(TEXT("opacity")) < .998) return TEXT("M_Glass");
    return Row->GetBoolField(TEXT("two")) ? TEXT("M_Two") : TEXT("M_Front");
}

static int32 District(int32 Id)
{
    if (Id < 19) return 0;      // two shells
    if (Id < 129) return 1;     // podium & foyer
    if (Id < 187) return 2;     // streets
    if (Id < 257) return 3;     // waterfront shops
    if (Id < 280) return 4;     // seawall
    if (Id < 2000) return 5;    // garden
    if (Id < 2151) return 6;    // hills
    if (Id < 3200) return 7;    // skyline
    if (Id < 4100) return 8;    // bridges
    return 9 + (Id - 4100) / 100; // boats, light fittings, visitors
}

bool Groups(const FRow& Scene, TArray<FBatch>& Batches)
{
    Batches.Reset();
    TMap<int32,int32> Current;
    int64 End = 0;
    for (const auto& Index : Scene->GetArrayField(TEXT("meshes")))
    {
        const FRow Row = Index->AsObject();
        if (!Row) return false;
        int32 Id = Row->GetIntegerField(TEXT("id"));
        const int32 Nv = Row->GetIntegerField(TEXT("vertices"));
        const int32 Ni = Row->GetIntegerField(TEXT("indices"));
        if (Nv < 3 || Nv > 4000000 || Ni < 3 || Ni > 12000000 || Ni % 3 ||
            Row->GetNumberField(TEXT("offset")) != static_cast<double>(End)) return false;
        End += int64(Nv)*36 + int64(Ni)*4;
        const bool Cast = Row->GetBoolField(TEXT("cast"));
        const int32 Key = District(Id)*2 + int32(Cast);
        int32* Found = Current.Find(Key);
        if (!Found || Batches[*Found].Triangles + Ni/3 > 95000 || Batches[*Found].Items.Num()>=42)
        {
            const int32 Number = Batches.Num();
            Found = &Current.Add(Key, Number);
            FBatch& Batch = Batches.AddDefaulted_GetRef();
            Batch.Name = FString::Printf(TEXT("SM_Block%03d"), Number);
            Batch.Cast = Cast;
        }
        FBatch& Batch = Batches[*Found];
        Batch.Items.Add(Row);
        Batch.Triangles += Ni/3;
    }
    return !Batches.IsEmpty() && End < MAX_int32;
}
}
