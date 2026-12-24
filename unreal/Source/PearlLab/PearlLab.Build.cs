using UnrealBuildTool;

public class PearlLab : ModuleRules
{
    public PearlLab(ReadOnlyTargetRules Target) : base(Target)
    {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        PublicDependencyModuleNames.AddRange(new[] {
            "Core", "CoreUObject", "Engine", "InputCore", "Json",
            "RenderCore", "RHI", "ImageWrapper", "ImageCore", "ProceduralMeshComponent"
        });
    }
}
