from io import BytesIO
from typing import Optional

import httpx
import imagehash
from PIL import Image


async def compute_image_phash_from_url(url: Optional[str], timeout: float = 10.0) -> Optional[str]:
  if not url:
    return None
  try:
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
      resp = await client.get(url)
      if resp.status_code != 200:
        return None
      img = Image.open(BytesIO(resp.content)).convert('RGB')
      return str(imagehash.phash(img))
  except Exception:
    return None


def phash_distance(hash_a: Optional[str], hash_b: Optional[str]) -> Optional[int]:
  if not hash_a or not hash_b:
    return None
  try:
    return int(imagehash.hex_to_hash(hash_a) - imagehash.hex_to_hash(hash_b))
  except Exception:
    return None
