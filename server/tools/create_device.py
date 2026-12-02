"""Botsiz qurilma yaratish:  python -m tools.create_device "Bemor 1" """
import asyncio
import sys

from app.db import create_device, get_sessionmaker, init_db


async def main(name: str) -> None:
    await init_db()
    async with get_sessionmaker()() as s:
        dev, token = await create_device(s, name)
    print(f"Qurilma: {dev.name} (id {dev.id})")
    print(f"TOKEN (qurilmaga):   {token}")
    print(f"ULASH (Telegramda):  /ulash {dev.pair_code}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "YaraGuard"))
