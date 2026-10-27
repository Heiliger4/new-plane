"""
Seed profile pictures: free portrait photos from Unsplash, cropped to the face, stored like an uploaded
avatar. Without internet access an illustrated face is drawn instead, so seeding never fails over it.
"""

# Python imports
import hashlib
import io
import urllib.request
import uuid

# Module imports
from plane.db.models import FileAsset

from seed.lib.images import face_avatar_png

# Unsplash portrait photos (free to use under the Unsplash licence)
PORTRAITS = {
    "female": [
        "1494790108377-be9c29b29330",
        "1438761681033-6461ffad8d80",
        "1544005313-94ddf0286df2",
        "1534528741775-53994a69daeb",
        "1517841905240-472988babdf9",
        "1524504388940-b1c1722653e1",
        "1531123897727-8f129e1688ce",
        "1580489944761-15a19d654956",
        "1573496359142-b8d87734a5a2",
        "1487412720507-e7ab37603c6f",
    ],
    "male": [
        "1500648767791-00dcc994a43e",
        "1507003211169-0a1dd7228f2d",
        "1472099645785-5658abf4ff4e",
        "1506794778202-cad84cf45f1d",
        "1519085360753-af0119f7cbe7",
        "1599566150163-29194dcaad36",
        "1570295999919-56ceb5ecca61",
        "1539571696357-5a69c17a67c6",
        "1492562080023-ab3db95bfbce",
        "1531427186611-ecfd6d936c79",
    ],
}
PORTRAIT_URL = "https://images.unsplash.com/photo-{id}?w=256&h=256&fit=crop&crop=faces&q=80"

# so the seed people get a photo that fits their name
FEMALE_NAMES = {"liya", "hana", "bethlehem", "eyerusalem", "mahlet", "selam", "meron", "ruth", "tsion"}

# names the generated avatars are stored under: the old initials badge, the drawn face and the photo
GENERATED_NAMES = {"avatar.png", "face.png", "portrait.jpg"}


def guess_group(user):
    first = (user.first_name or user.display_name or "").split(".")[0].strip().lower()
    if first in FEMALE_NAMES:
        return "female"
    if first:
        return "male" if first not in FEMALE_NAMES and hashlib.sha256(first.encode()).digest()[0] % 3 else "female"
    return "male"


def has_generated_or_no_avatar(user):
    """True when the person has no picture, or only one made by a seed (never one they uploaded)."""
    if user.avatar and not user.avatar_asset_id:
        return False
    if not user.avatar_asset_id:
        return True
    asset = user.avatar_asset
    return (asset.attributes or {}).get("name") in GENERATED_NAMES and str(asset.asset).startswith("user-")


def download_portrait(photo_id, timeout=8):
    url = PORTRAIT_URL.format(id=photo_id)
    # only ever the fixed https image host (never file:// or another scheme)
    if not url.startswith("https://images.unsplash.com/"):
        return None
    try:
        # The URL is checked to be the fixed https image host just above
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310  # nosec B310
            if response.status == 200 and response.headers.get_content_type() == "image/jpeg":
                return response.read()
    except Exception:  # offline or blocked: the caller draws a face instead
        return None
    return None


def give_picture(user, storage, photo_id=None):
    """
    Upload a portrait (or, without one, a drawn face) for `user` and make it their avatar.
    Returns "photo", "drawn" or None when storage refused it.
    """
    content = download_portrait(photo_id) if photo_id else None
    if content:
        name, content_type, kind = "portrait.jpg", "image/jpeg", "photo"
    else:
        content = face_avatar_png(user.email or str(user.id))
        name, content_type, kind = "face.png", "image/png", "drawn"
    asset_key = f"user-{uuid.uuid4().hex}-{name}"
    try:
        uploaded = storage.upload_file(io.BytesIO(content), asset_key, content_type=content_type)
    except Exception:  # unreachable storage must not break the caller
        uploaded = False
    if not uploaded:
        return None
    asset = FileAsset.objects.create(
        attributes={"name": name, "type": content_type, "size": len(content)},
        asset=asset_key,
        size=len(content),
        user=user,
        created_by=user,
        entity_type=FileAsset.EntityTypeContext.USER_AVATAR,
        is_uploaded=True,
    )
    user.avatar_asset = asset
    user.save(update_fields=["avatar_asset"])
    return kind


class PortraitPicker:
    """Hands out portraits so people don't share a photo until the list runs out."""

    def __init__(self):
        self.next = {group: 0 for group in PORTRAITS}

    def pick(self, user):
        group = guess_group(user)
        photos = PORTRAITS[group]
        photo = photos[self.next[group] % len(photos)]
        self.next[group] += 1
        return photo
