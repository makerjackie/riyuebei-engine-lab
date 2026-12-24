#include "Forge.h"

#include "Engine/Texture2D.h"
#include "ImageUtils.h"
#include "ImageCore.h"
#include "AssetCompilingManager.h"

namespace Pearl::Forge
{
static bool Plate(const FString& Path, bool Wrap, bool Sky)
{
    if (Path.Contains(TEXT("..")) || !FPaths::IsRelative(Path) ||
        !(Path.StartsWith(TEXT("sky/")) || Path.StartsWith(TEXT("textures/"))))
        return false;
    FImage Im;
    if (!FImageUtils::LoadImage(*(StagePath()/Path),Im))
    {
        UE_LOG(LogTemp, Error, TEXT("Cannot load %s"),*Path);
        return false;
    }
    Im.ChangeFormat(Sky?ERawImageFormat::RGBA16F:ERawImageFormat::BGRA8,Sky?EGammaSpace::Linear:EGammaSpace::sRGB);
    const FString Name = ImageName(Path);
    UTexture2D* Tex = CastChecked<UTexture2D>(FImageUtils::CreateTexture(
        ETextureClass::TwoD,Im,Make(Name),Name,RF_Public|RF_Standalone,false));
    Tex->SRGB = !Sky;
    Tex->CompressionSettings = Sky ? TC_HDR : TC_Default;
    Tex->LODGroup = Sky ? TEXTUREGROUP_Skybox : TEXTUREGROUP_World;
    Tex->AddressX = Wrap||Sky ? TA_Wrap : TA_Clamp;
    Tex->AddressY = Wrap&&!Sky ? TA_Wrap : TA_Clamp;
    Tex->MipGenSettings = Sky ? TMGS_SimpleAverage : TMGS_Sharpen2;
    Tex->NeverStream = true;
    Tex->PostEditChange();
    FAssetCompilingManager::Get().FinishAllCompilation();
    return Save(Tex);
}

bool Textures(const FRow& Scene, const FRow& Shots)
{
    TSet<FString> Seen;
    for (const auto& Obj : Scene->GetArrayField(TEXT("meshes")))
    {
        const auto& Part = Obj->AsObject();
        const FString Path = Part->GetStringField(TEXT("map"));
        if (Path.IsEmpty()||Seen.Contains(Path)) continue;
        if (!Plate(Path,Part->GetBoolField(TEXT("repeat")),false)) return false;
        Seen.Add(Path);
    }
    for (const auto& Obj : Shots->GetArrayField(TEXT("shots")))
    {
        const FString Path = Obj->AsObject()->GetStringField(TEXT("sky"));
        if (Seen.Contains(Path)) continue;
        if (!Plate(Path,true,true)) return false;
        Seen.Add(Path);
    }
    UE_LOG(LogTemp,Display,TEXT("PEARL_TEXTURES %d sRGB + HDR files"),Seen.Num());
    return true;
}
}
