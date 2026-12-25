#pragma once
#include "StageData.h"

namespace Pearl::Forge
{
    UPackage* Make(const FString& Name);
    bool Save(UObject* AssetObject);
    bool Materials();
    bool Ocean();
    bool Textures(const FRow& Scene, const FRow& Shots);
    bool Geometry(const FRow& Scene);
}
