class OneDudeAI_GroupPlay:
    """JS-only trigger node. Never wired, never executed — see js/group_play/index.js."""

    CATEGORY = "OneDudeAI"
    RETURN_TYPES = ()
    FUNCTION = "noop"
    OUTPUT_NODE = False

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {}}

    def noop(self):
        return ()


from .cover_switch import OneDudeAI_CoverSwitch, OneDudeAI_EnginePick  # noqa: E402
from .lyrics_section import OneDudeAI_SectionLyrics  # noqa: E402

NODE_CLASS_MAPPINGS = {
    "OneDudeAI_GroupPlay": OneDudeAI_GroupPlay,
    "OneDudeAI_CoverSwitch": OneDudeAI_CoverSwitch,
    "OneDudeAI_SectionLyrics": OneDudeAI_SectionLyrics,
    "OneDudeAI_EnginePick": OneDudeAI_EnginePick,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "OneDudeAI_GroupPlay": "Group Play",
    "OneDudeAI_CoverSwitch": "Cover Switch (singer + style)",
    "OneDudeAI_SectionLyrics": "Section Lyrics (words of the picked part)",
    "OneDudeAI_EnginePick": "Engine Pick (runs the picked model)",
}
