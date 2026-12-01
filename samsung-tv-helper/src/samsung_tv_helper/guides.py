"""Step-by-step guides for things Samsung only allows from the TV's own menus.

Samsung doesn't let outside programs delete apps or clear storage, so Claude
uses the remote-control buttons to help, and the person confirms on the TV.
Claude can't see the screen, so each guide asks the person to say what they see.
Menu names vary a little between model years; the guides call out the common variants.
"""

from __future__ import annotations


def _era(year: int | None) -> str:
    if year is None:
        return "unknown"
    if year <= 2017:
        return "2016-2017"
    if year <= 2019:
        return "2018-2019"
    return "2020+"


def remove_app_guide(app_name: str, year: int | None) -> str:
    era = _era(year)
    common = (
        f"Removing '{app_name}'. The TV will ask you to confirm, so nothing is deleted "
        "unless you press Delete/OK yourself. Built-in Samsung apps usually can't be deleted "
        "(the option is greyed out); that's normal and protects the TV.\n\n"
    )
    if era == "2016-2017":
        steps = (
            "1. I've pressed HOME. Move to 'APPS' on the bottom bar and press OK (Enter).\n"
            "2. Choose 'Options' (or the gear/settings icon) at the top right, then 'Delete'.\n"
            f"3. Select '{app_name}', then choose 'Delete' and confirm.\n"
        )
    elif era == "2018-2019":
        steps = (
            "1. I've pressed HOME. Move left to 'APPS' and press OK (Enter).\n"
            "2. Press UP to the settings gear at the top right of the Apps screen and press OK.\n"
            f"3. Highlight '{app_name}', press DOWN to 'Delete' and press OK, then confirm.\n"
        )
    else:
        steps = (
            "1. I've pressed HOME. Open 'APPS', then the settings gear at the top right.\n"
            f"2. Highlight '{app_name}', choose 'Delete' and confirm.\n"
        )
    return (
        common + steps
        + "\nTell me what's on screen at any point and I can press the buttons for you."
    )


def free_up_space_guide(year: int | None) -> str:
    era = _era(year)
    parts = [
        "Ways to free up space and make the TV run smoother (best results first):\n",
        "1. Cold restart (clears memory, fixes most slowness): unplug the TV from the wall for "
        "60 seconds, then plug it back in. Turning it off with the remote only puts it in standby. "
        "On many models you can also hold the remote's power button until the Samsung logo appears.",
        "2. Delete apps you don't use: use list_tv_apps, pick the ones to remove, and I'll guide "
        "you through each one (you confirm every deletion on the TV).",
    ]
    if era == "2020+":
        parts.append(
            "3. Device Care: Settings > Support > Device Care > Manage Storage. Pick an app and "
            "choose 'Clear cache'. 'Start Device Care' also scans and tidies up."
        )
    else:
        parts.append(
            "3. Your model year has no 'clear cache' button. Deleting and reinstalling a big app "
            "(e.g. YouTube or Netflix) clears its stored data and often speeds it up."
        )
    parts.append(
        "4. Last resort, Reset Smart Hub: Settings > Support > Self Diagnosis > Reset Smart Hub "
        "(PIN is 0000 unless you changed it). This removes ALL downloaded apps and their logins, "
        "so only do it if the TV is still slow after the steps above. I won't do this step for you."
    )
    parts.append(
        "5. Keep the software current: Settings > Support > Software Update > Update Now."
    )
    return "\n".join(parts)


def background_options(frame_tv: bool, year: int | None) -> str:
    if frame_tv:
        return (
            "This is a Frame TV, so I can manage Art Mode for you: upload your own pictures "
            "(upload_art), list what's on the TV (list_art), and choose what's shown (show_art). "
            "Samsung TVs can't run animated/live wallpapers or install custom themes; Art Mode "
            "with your own photos is the closest thing."
        )
    if year is not None and year >= 2018:
        return (
            "This TV isn't a Frame, so programs can't upload backgrounds to it. If it's a QLED, "
            "it has Ambient Mode: I can press the 'ambient' button (or you can press the "
            "Ambient button on the remote) and you can choose from Samsung's built-in decor, "
            "info and photo styles. On Ambient Mode you can also use your own photos through "
            "the SmartThings phone app. Samsung TVs can't run live wallpapers or custom themes."
        )
    return (
        "On this model Samsung doesn't offer custom backgrounds, live wallpapers or themes, "
        "and outside programs can't add them. The cleanup and app tools still work."
    )
