#include "Forge.h"
#include "MaterialEditingLibrary.h"
#include "Materials/Material.h"
#include "Materials/MaterialExpressionCameraVectorWS.h"
#include "Materials/MaterialExpressionCustom.h"
#include "Materials/MaterialExpressionTextureCoordinate.h"
#include "Materials/MaterialExpressionTextureObjectParameter.h"
#include "Materials/MaterialExpressionVectorParameter.h"
#include "Materials/MaterialExpressionVertexColor.h"
#include "Materials/MaterialExpressionWorldPosition.h"
#include "Engine/Texture2D.h"
#include "Misc/FileHelper.h"

namespace Pearl::Forge
{
class FGraph
{
public:
    UMaterial* Mat;
    int32 Y = -980;
    explicit FGraph(const FString& Name)
    {
        Mat=NewObject<UMaterial>(Make(Name),*Name,RF_Public | RF_Standalone);
        Mat->PreEditChange(nullptr);
    }

    template<class T> T* Node(int32 X=-1180)
    {
        T* E=CastChecked<T>(UMaterialEditingLibrary::CreateMaterialExpression(Mat,T::StaticClass(),X,Y));
        Y+=165;
        return E;
    }

    UMaterialExpression* Param(const TCHAR* Key, const FLinearColor& Value)
    {
        auto* V = Node<UMaterialExpressionVectorParameter>();
        V->ParameterName=Key;
        V->DefaultValue=Value;
        return V;
    }

    UMaterialExpression* Texture(const TCHAR* Key, const TCHAR* Reference, bool HDR=false)
    {
        auto* T = Node<UMaterialExpressionTextureObjectParameter>();
        T->ParameterName=Key;
        T->Texture=LoadObject<UTexture2D>(nullptr,Reference);
        T->SamplerType = HDR?SAMPLERTYPE_LinearColor:SAMPLERTYPE_Color;
        checkf(T->Texture,TEXT("Missing texture %s"),Reference);
        return T;
    }

    UMaterialExpressionCustom* Block(const FString& Name, int32 Position=-490)
    {
        auto* Code=Node<UMaterialExpressionCustom>(Position);
        Code->MaterialExpressionEditorY=-210;
        Code->Description=Name;
        Code->OutputType=CMOT_Float3;
        Code->Inputs.Reset();
        FString Path=FPaths::ProjectDir()/TEXT("StageShaders")/(Name+TEXT(".ush"));
        checkf(FFileHelper::LoadFileToString(Code->Code,*Path),TEXT("Cannot open %s"),*Path);
        return Code;
    }

    static void In(UMaterialExpressionCustom* Code,const TCHAR* Key, UMaterialExpression* From)
    {
        auto& Input=Code->Inputs.AddDefaulted_GetRef();
        Input.InputName=Key;
        Input.Input.Connect(0,From);
    }

    static void Out(UMaterialExpressionCustom* Code,const TCHAR* Key, ECustomMaterialOutputType Type)
    {
        auto& Extra = Code->AdditionalOutputs.AddDefaulted_GetRef();
        Extra.OutputName=Key;
        Extra.OutputType=Type;
    }

    bool Finish()
    {
        Mat->PostEditChange();
        return Save(Mat);
    }
};

static bool SurfaceGraph(const FString& Name,bool TwoSided,bool Mask,bool Glass)
{
    FGraph G(Name);
    G.Mat->TwoSided=TwoSided;
    G.Mat->BlendMode = Mask ? BLEND_Masked : Glass ? BLEND_Translucent : BLEND_Opaque;
    if (Glass) G.Mat->TranslucencyLightingMode=TLM_Surface;
    G.Mat->OpacityMaskClipValue=.5f;
    auto* Code=G.Block(TEXT("Facade"));
    G.In(Code,TEXT("Atlas"),G.Texture(TEXT("Atlas"),TEXT("/Engine/EngineResources/WhiteSquareTexture.WhiteSquareTexture")));
    G.In(Code,TEXT("St"),G.Node<UMaterialExpressionTextureCoordinate>());
    G.In(Code,TEXT("PositionCm"),G.Node<UMaterialExpressionWorldPosition>());
    G.In(Code,TEXT("EyeRay"),G.Node<UMaterialExpressionCameraVectorWS>());
    G.In(Code,TEXT("Colour"),G.Node<UMaterialExpressionVertexColor>());
    G.In(Code,TEXT("Tint"),G.Param(TEXT("Tint"), FLinearColor::White));
    G.In(Code,TEXT("Properties"),G.Param(TEXT("Properties"),FLinearColor(.1f,.46f,0)));
    G.In(Code,TEXT("LightTint"),G.Param(TEXT("LightTint"),FLinearColor::Black));
    G.In(Code,TEXT("Sheet"),G.Param(TEXT("Sheet"),FLinearColor(1,0,0)));
    G.In(Code,TEXT("Climate"),G.Param(TEXT("Climate"),FLinearColor::Black));
    G.Out(Code,TEXT("MetalOut"),CMOT_Float1);
    G.Out(Code,TEXT("RoughOut"),CMOT_Float1);
    G.Out(Code,TEXT("Illumination"),CMOT_Float3);
    G.Out(Code,TEXT("Coverage"),CMOT_Float1);
    Code->RebuildOutputs();
    auto* Pins=G.Mat->GetEditorOnlyData();
    Pins->BaseColor.Connect(0,Code);
    Pins->Metallic.Connect(1,Code);
    Pins->Roughness.Connect(2,Code);
    Pins->EmissiveColor.Connect(3,Code);
    if (Mask) Pins->OpacityMask.Connect(4,Code);
    if (Glass) Pins->Opacity.Connect(4,Code);
    return G.Finish();
}

static bool SkyGraph()
{
    FGraph G(TEXT("M_Sky"));
    G.Mat->TwoSided=true;
    G.Mat->SetShadingModel(MSM_Unlit);
    G.Mat->bIsSky=true;
    auto* Code=G.Block(TEXT("Atmosphere"));
    G.In(Code,TEXT("SkyPlate"),G.Texture(TEXT("SkyPlate"),TEXT("/Game/Generated/T_ember.T_ember"),true));
    G.In(Code,TEXT("EyeRay"),G.Node<UMaterialExpressionCameraVectorWS>());
    G.In(Code,TEXT("Climate"),G.Param(TEXT("Climate"),FLinearColor::White));
    G.In(Code,TEXT("Skyline"),G.Param(TEXT("Skyline"),FLinearColor::Gray));
    Code->RebuildOutputs();
    G.Mat->GetEditorOnlyData()->EmissiveColor.Connect(0,Code);
    return G.Finish();
}

static bool SeaGraph()
{
    FGraph G(TEXT("M_Ocean"));
    G.Mat->TwoSided=true;
    G.Mat->bTangentSpaceNormal=false;
    auto* P=G.Node<UMaterialExpressionWorldPosition>();
    P->WorldPositionShaderOffset=WPT_ExcludeAllShaderOffsets;
    auto* Clock=G.Param(TEXT("Climate"),FLinearColor::White);
    auto* Shape=G.Block(TEXT("Displace"),-210);
    Shape->MaterialExpressionEditorY=590;
    G.In(Shape,TEXT("PositionCm"),P);
    G.In(Shape,TEXT("Climate"),Clock);
    Shape->RebuildOutputs();
    auto* Code=G.Block(TEXT("Ocean"));
    G.In(Code,TEXT("PositionCm"),P);
    G.In(Code,TEXT("Climate"),Clock);
    G.In(Code,TEXT("EyeRay"),G.Node<UMaterialExpressionCameraVectorWS>());
    G.In(Code,TEXT("KeyDir"),G.Param(TEXT("KeyDir"),FLinearColor::White));
    G.In(Code,TEXT("KeyRGB"),G.Param(TEXT("KeyRGB"),FLinearColor::White));
    G.In(Code,TEXT("SkyPlate"),G.Texture(TEXT("SkyPlate"),TEXT("/Game/Generated/T_ember.T_ember"),true));
    G.In(Code,TEXT("Harbour"),G.Texture(TEXT("Harbour"),TEXT("/Game/Generated/T_ember.T_ember"),true));
    G.In(Code,TEXT("PortAxis"),G.Param(TEXT("PortAxis"),FLinearColor::Black));
    G.In(Code,TEXT("PortUp"),G.Param(TEXT("PortUp"),FLinearColor::Black));
    G.In(Code,TEXT("PortSide"),G.Param(TEXT("PortSide"),FLinearColor::Black));
    G.Out(Code,TEXT("Slope"),CMOT_Float3);
    G.Out(Code,TEXT("SmoothSea"),CMOT_Float1);
    G.Out(Code,TEXT("Shimmer"),CMOT_Float3);
    G.Out(Code,TEXT("Conductor"),CMOT_Float1);
    Code->RebuildOutputs();
    auto* Pins=G.Mat->GetEditorOnlyData();
    Pins->WorldPositionOffset.Connect(0,Shape);
    Pins->BaseColor.Connect(0,Code);
    Pins->Normal.Connect(1,Code);
    Pins->Roughness.Connect(2,Code);
    Pins->EmissiveColor.Connect(3,Code);
    Pins->Specular.Connect(4,Code);
    return G.Finish();
}

bool Materials()
{
    return SurfaceGraph(TEXT("M_Two"),true,false,false)
        && SurfaceGraph(TEXT("M_Front"),false,false,false)
        && SurfaceGraph(TEXT("M_Mask"),true,true,false)
        && SurfaceGraph(TEXT("M_Glass"),true,false,true)
        && SkyGraph() && SeaGraph();
}
}
