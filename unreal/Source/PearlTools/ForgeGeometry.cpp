#include "Forge.h"

#include "Engine/StaticMesh.h"
#include "Materials/Material.h"
#include "MeshDescription.h"
#include "StaticMeshAttributes.h"
#include "Misc/FileHelper.h"
#include "AssetCompilingManager.h"

namespace Pearl::Forge
{
struct FSurveyVertex
{
    FVector3f P;
    FVector3f N;
    FVector2f UV;
    uint8 R, G, B, Tag;
};
static_assert(sizeof(FSurveyVertex)==36);

static bool Block(const FBatch& Group, const TArray<uint8>& Bytes)
{
    UStaticMesh* Mesh = NewObject<UStaticMesh>(Make(Group.Name), *Group.Name, RF_Public | RF_Standalone);
    Mesh->InitResources();
    FStaticMeshSourceModel& Model = Mesh->AddSourceModel();
    auto& Build = Model.BuildSettings;
    Build.bRecomputeNormals = false;
    Build.bRecomputeTangents = false;
    Build.bGenerateLightmapUVs = false;
    Build.bRemoveDegenerates = true;
    Build.bUseFullPrecisionUVs = true;
    Build.bUseHighPrecisionTangentBasis = true;
    const int32 FirstId = Group.Items[0]->GetIntegerField(TEXT("id"));
    Build.DistanceFieldResolutionScale = FirstId>=280 ? 0.f : .45f;
    Build.bGenerateDistanceFieldAsIfTwoSided = FirstId<129;
    auto* Data = Mesh->CreateMeshDescription(0);
    FStaticMeshAttributes Attr(*Data);
    Attr.Register();
    auto Positions = Attr.GetVertexPositions();
    auto Normals = Attr.GetVertexInstanceNormals();
    auto UVs = Attr.GetVertexInstanceUVs();
    UVs.SetNumChannels(1);
    auto Colours = Attr.GetVertexInstanceColors();
    auto Tangents = Attr.GetVertexInstanceTangents();
    auto Signs = Attr.GetVertexInstanceBinormalSigns();
    auto Names = Attr.GetPolygonGroupMaterialSlotNames();
    Data->ReserveNewVertices(Group.Triangles*2);
    Data->ReserveNewVertexInstances(Group.Triangles*3);
    Data->ReserveNewEdges(Group.Triangles*3);
    Data->ReserveNewTriangles(Group.Triangles);
    Data->ReserveNewPolygons(Group.Triangles);
    Data->ReserveNewPolygonGroups(Group.Items.Num());

    for (const FRow& Part : Group.Items)
    {
        const int32 Nv = Part->GetIntegerField(TEXT("vertices"));
        const int32 Ni = Part->GetIntegerField(TEXT("indices"));
        const int32 Id = Part->GetIntegerField(TEXT("id"));
        const int64 Offset = Part->GetIntegerField(TEXT("offset"));
        if (Offset < 0 || Offset + Nv*36LL + Ni*4LL > Bytes.Num()) return false;
        const auto* Source = reinterpret_cast<const FSurveyVertex*>(Bytes.GetData()+Offset);
        const auto* Indices = reinterpret_cast<const uint32*>(Source + Nv);
        const FName Slot(*FString::Printf(TEXT("P_%d"),Id));
        Mesh->GetStaticMaterials().Emplace(UMaterial::GetDefaultMaterial(MD_Surface), Slot, Slot);
        const auto PolygonGroup = Data->CreatePolygonGroup();
        Names[PolygonGroup] = Slot;
        TArray<FVertexID> Vert;
        Vert.Reserve(Nv);
        for (int32 I=0;I<Nv;I++)
        {
            const auto V = Data->CreateVertex();
            Vert.Add(V);
            Positions[V] = Normal(Source[I].P)*100.f;
            if (Positions[V].ContainsNaN()) return false;
        }
        for (int32 I=0;I<Ni;I+=3)
        {
            const uint32* Face = Indices+I;
            if (FMath::Max3(Face[0],Face[1],Face[2])>=uint32(Nv)) return false;
            const FVector3f P0 = Positions[Vert[Face[0]]];
            const auto Cross = FVector3f::CrossProduct(Positions[Vert[Face[1]]]-P0,Positions[Vert[Face[2]]]-P0);
            if (Cross.SizeSquared()<.0000001f) continue;
            // Reflection from the canonical right-handed frame also changes
            // CCW fronts to UE's clockwise convention. Keep the index order.
            FVertexInstanceID Corners[3];
            for (int32 J=0;J<3;J++)
            {
                const auto& V = Source[Face[J]];
                const auto Corner = Data->CreateVertexInstance(Vert[Face[J]]);
                Corners[J]=Corner;
                const FVector3f N = Normal(V.N).GetSafeNormal();
                Normals[Corner] = N;
                const FVector3f Axis = FMath::Abs(N.Z)>.96f ? FVector3f::YAxisVector : FVector3f::ZAxisVector;
                Tangents[Corner] = FVector3f::CrossProduct(Axis,N).GetSafeNormal();
                Signs[Corner] = 1.f;
                UVs.Set(Corner,0,V.UV);
                Colours[Corner] = FVector4f(V.R/255.f,V.G/255.f,V.B/255.f,1.f);
            }
            Data->CreateTriangle(PolygonGroup,MakeArrayView(Corners));
        }
    }
    Mesh->CommitMeshDescription(0);
    Mesh->SetLightingGuid();
    Mesh->Build();
    FAssetCompilingManager::Get().FinishAllCompilation();
    if (!Save(Mesh)) return false;
    UE_LOG(LogTemp,Display,TEXT("PEARL_BLOCK %s %d materials, %d input triangles"),*Group.Name,Group.Items.Num(),Group.Triangles);
    return true;
}

bool Geometry(const FRow& Scene)
{
    TArray<uint8> Bytes;
    TArray<FBatch> Batches;
    if (!Groups(Scene,Batches) || !FFileHelper::LoadFileToArray(Bytes,*(StagePath()/TEXT("scene.bin")))) return false;
    for (const FBatch& Group : Batches)
    {
        if (!Block(Group,Bytes)) return false;
    }
    return true;
}
}
