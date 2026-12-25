#include "PearlBakeCommandlet.h"

#include "Forge.h"
#include "Misc/PackageName.h"
#include "UObject/SavePackage.h"
#include "AssetRegistry/AssetRegistryModule.h"

IMPLEMENT_MODULE(FDefaultModuleImpl, PearlTools);

UPearlBakeCommandlet::UPearlBakeCommandlet()
{
    IsClient = false;
    IsEditor = true;
    IsServer = false;
    LogToConsole = true;
}

namespace Pearl::Forge
{
UPackage* Make(const FString& Name)
{
    UPackage* Package = CreatePackage(*Asset(Name));
    Package->MarkAsFullyLoaded();
    return Package;
}

bool Save(UObject* AssetObject)
{
    UPackage* Package = AssetObject->GetOutermost();
    FString Path = FPackageName::LongPackageNameToFilename(Package->GetName(),FPackageName::GetAssetPackageExtension());
    IFileManager::Get().MakeDirectory(*FPaths::GetPath(Path),true);
    FAssetRegistryModule::AssetCreated(AssetObject);
    FSavePackageArgs Args;
    Args.TopLevelFlags = RF_Public | RF_Standalone;
    Args.SaveFlags = SAVE_NoError;
    if (!UPackage::SavePackage(Package,AssetObject,*Path,Args))
    {
        UE_LOG(LogTemp,Error,TEXT("Could not save %s"),*Path);
        return false;
    }
    return true;
}
}

int32 UPearlBakeCommandlet::Main(const FString& Params)
{
    using namespace Pearl;
    FString Part = TEXT("All");
    FParse::Value(*Params, TEXT("Part="), Part);
    auto Needs = [&Part](const TCHAR* Token) {return Part==TEXT("All") || Part==Token;};
    FRow Scene = ReadJson(StagePath() / TEXT("scene.json"));
    FRow Shots = ReadJson(StagePath() / TEXT("shots.json"));
    if (!Scene || !Shots) return 1;
    if (!(Needs(TEXT("Materials"))||Needs(TEXT("Textures"))||Needs(TEXT("Geometry"))||Needs(TEXT("Ocean")))) return 2;
    if (Needs(TEXT("Textures")) && !Forge::Textures(Scene,Shots)) return 3;
    if (Needs(TEXT("Materials")) && !Forge::Materials()) return 4;
    if (Needs(TEXT("Geometry")) && !Forge::Geometry(Scene)) return 5;
    if (Needs(TEXT("Ocean")) && !Forge::Ocean()) return 6;
    UE_LOG(LogTemp,Display,TEXT("PEARL_BAKED %s"),*Part);
    return 0;
}
