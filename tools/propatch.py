"""Patch libil2cpp.so (arm64) to disable ads and unlock Pro/IAP features.

Addresses are for Fruit Ninja 3.98.6 (908125) arm64; every site's first word
is verified against the expected original instruction before patching.
"""
import struct

DELTA = 0x4000  # vaddr - file offset in the executable segment

MOV_W0_1 = 0x52800020
MOV_W0_0 = 0x52800000
RET = 0xD65F03C0

PATCHES = [
    # (name, vaddr, expected_first_word, replacement_words)
    ("DlcManager::NoAds",                             0x1C631F8, 0xF9401C08, (MOV_W0_1, RET)),
    ("NoAdsPopupSystem::get_WasOfferPurchased",       0x1E041D4, 0x3940C800, (MOV_W0_1, RET)),
    ("NoAdsPopupConfig::get_PopupEnabled",            0x1E03BFC, 0x39412000, (MOV_W0_0, RET)),
    ("NoAdsPopupSystem::ShowPopup",                   0x1E07954, 0xA9BF4FFE, (MOV_W0_0, RET)),
    ("PurchaseManager::IsProductPurchased",           0x1D07CB4, 0xF81F0FFE, (MOV_W0_1, RET)),
    ("UnlockableXP::IsUnlocked",                      0x1F6DE98, 0xF81E0FFE, (MOV_W0_1, RET)),
    ("InterstitialsController::CanShowInterstitial",  0x2089138, 0xA9BE57FE, (MOV_W0_0, RET)),
    ("AdManager::TryShowInterstitialAd",              0x207AA20, 0xF81D0FFE, (MOV_W0_0, RET)),
    ("AdPlacement::ShowInterstitial",                 0x20895C4, 0xA9BE57FE, (MOV_W0_0, RET)),
    ("CrossPromoManager::get_IsEnabled",              0x1C1E4B8, 0xA9BF4FFE, (MOV_W0_0, RET)),
    ("MiniEventManager::CheckIfEventIsActive",        0x1D78040, 0xD10143FF, (MOV_W0_0, RET)),
    ("DlcLandingOfferManager::RevealAfterLoading",    0x1C61D6C, 0xA9BE57FE, (MOV_W0_0, RET)),
    ("GoogleMobileAdsSDKManager::Initialise",         0x20674CC, 0xA9BE57FE, (MOV_W0_0, RET)),
    ("GoogleMobileAdsSDKManager::get_IsInitialised",  0x206717C, 0xF81E0FFE, (MOV_W0_0, RET)),
    ("FirebaseManager::Initialise",                   0x1FEBD58, 0xD101C3FF, (MOV_W0_0, RET)),
    ("FirebaseManager::get_IsInitialized",            0x1FEB8C8, 0x39408000, (MOV_W0_0, RET)),
    ("FirebaseAnalyticsManager::InitCoroutine",       0x1FEAF54, 0xA9BE57FE, (MOV_W0_0, RET)),
    ("PlayFabAuthManager::AttemptSocialProviderAuth", 0x20AC39C, 0xF81D0FFE, (MOV_W0_0, RET)),
    ("PlayFabAuthManager::SocialProviderSignIn",      0x20AC568, 0xA9BE57FE, (MOV_W0_0, RET)),
    ("PlayFabAuthManager::SocialProviderIsAuth",      0x20AC7CC, 0xA9BE57FE, (MOV_W0_0, RET)),
    ("RewardedAdTiersConfig::get_Enabled",            0x1E8A9A8, 0xF81F0FFE, (MOV_W0_0, RET)),
    ("RewardedAdTiersSystem::OnScreenShown",          0x1E8D1D8, 0xF81C0FFE, (MOV_W0_0, RET)),
]


def patch(so: bytes) -> bytes:
    buf = bytearray(so)
    for name, vaddr, expected, words in PATCHES:
        off = vaddr - DELTA
        actual = struct.unpack_from("<I", buf, off)[0]
        assert actual == expected, f"{name} @ {hex(vaddr)}: expected {hex(expected)}, got {hex(actual)}"
        for i, w in enumerate(words):
            struct.pack_into("<I", buf, off + 4 * i, w)
    print(f"propatch: {len(PATCHES)} Pro & No-Ads hooks applied")
    return bytes(buf)
