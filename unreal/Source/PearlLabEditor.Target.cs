using UnrealBuildTool;

public class PearlLabEditorTarget : TargetRules
{
    public PearlLabEditorTarget(TargetInfo Target) : base(Target)
    {
        Type = TargetType.Editor;
        DefaultBuildSettings = BuildSettingsVersion.Latest;
        IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
        ExtraModuleNames.Add("PearlLab");
    }
}
