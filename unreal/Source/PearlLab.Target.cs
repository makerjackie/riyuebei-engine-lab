using UnrealBuildTool;

public class PearlLabTarget : TargetRules
{
    public PearlLabTarget(TargetInfo Target) : base(Target)
    {
        Type = TargetType.Game;
        DefaultBuildSettings = BuildSettingsVersion.Latest;
        IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
        ExtraModuleNames.Add("PearlLab");
    }
}
