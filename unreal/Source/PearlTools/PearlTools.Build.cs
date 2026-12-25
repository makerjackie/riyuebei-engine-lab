using UnrealBuildTool;

public class PearlTools : ModuleRules
{
    public PearlTools(ReadOnlyTargetRules Target) : base(Target)
    {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        PrivateDependencyModuleNames.AddRange(new[] {
            "Core", "CoreUObject", "Engine", "UnrealEd", "Json", "ImageCore",
            "ImageWrapper", "AssetRegistry", "MeshDescription", "StaticMeshDescription",
            "MaterialEditor", "RenderCore", "RHI", "PearlLab", "Water"
        });
    }
}
