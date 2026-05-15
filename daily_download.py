#!/usr/bin/env python3
"""
Search for videos and download a limited batch with yt-dlp.

Use this only for videos you own, are licensed to download, or are otherwise
permitted to save under the site's terms.
"""

from __future__ import annotations

import argparse
import asyncio
import random
import subprocess
import sys
from pathlib import Path
from typing import AsyncIterable

from pornhub_api import PornhubApi, exceptions
from pornhub_api.backends.aiohttp import AioHttpBackend
from pornhub_api.schemas.search import VideoSearchResult
from pornhub_api.schemas.video import Video


def parse_words(raw_words: list[str]) -> list[str]:
    words: list[str] = []
    for raw_word in raw_words:
        words.extend(word.strip() for word in raw_word.split(",") if word.strip())
    return words


def tag_value(tag: object) -> str:
    return getattr(tag, "tag_name", str(tag))


def category_value(category: object) -> str:
    return getattr(category, "category", str(category))


async def find_videos_by_random_tags(
    word: str,
    backend: AioHttpBackend,
    *,
    pages: int,
    ordering: str | None,
    period: str | None,
    tags_per_search: int,
) -> AsyncIterable[Video]:
    api = PornhubApi(backend=backend)
    tag_initial = word[0].lower()

    tags_response = await api.video.tags(tag_initial)
    categories_response = await api.video.categories()

    tags = [tag_value(tag) for tag in tags_response.tags]
    categories = [category_value(category) for category in categories_response.categories]
    if not tags or not categories:
        return

    selected_tags = random.sample(tags, min(tags_per_search, len(tags)))
    selected_category = random.choice(categories)

    print(
        "Search:",
        f"word={word}",
        f"tags={','.join(selected_tags)}",
        f"category={selected_category}",
    )

    for page in range(1, pages + 1):
        try:
            result: VideoSearchResult = await api.search.search_videos(
                page=page,
                ordering=ordering,
                tags=selected_tags,
                category=selected_category,
                period=period,
            )
        except exceptions.response.NoVideoError:
            return

        if not result.size():
            return

        for video in result:
            yield video


async def search_videos(
    words: list[str],
    *,
    pages: int,
    limit: int,
    ordering: str | None,
    period: str | None,
    min_views: int,
    tags_per_search: int,
) -> list[Video]:
    selected: list[Video] = []
    seen_ids: set[str] = set()

    async with AioHttpBackend() as backend:
        for word in words:
            async for video in find_videos_by_random_tags(
                word,
                backend,
                pages=pages,
                ordering=ordering,
                period=period,
                tags_per_search=tags_per_search,
            ):
                if video.video_id in seen_ids:
                    continue
                if video.views < min_views:
                    continue

                seen_ids.add(video.video_id)
                selected.append(video)

                if len(selected) >= limit:
                    return selected

    return selected


def write_url_file(path: Path, videos: list[Video]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = "\n".join(str(video.url) for video in videos)
    if content:
        content += "\n"
    path.write_text(content, encoding="utf-8")


def download_videos(
    urls: list[str],
    *,
    output_dir: Path,
    archive: Path,
    max_downloads: int,
) -> int:
    if not urls:
        print("No matching videos found.")
        return 0

    output_dir.mkdir(parents=True, exist_ok=True)

    command = [
        sys.executable,
        "-m",
        "yt_dlp",
        "--download-archive",
        str(archive),
        "--no-overwrites",
        "--continue",
        "--ignore-errors",
        "--max-downloads",
        str(max_downloads),
        "--restrict-filenames",
        "--output",
        str(output_dir / "%(upload_date>%Y-%m-%d)s_%(title).180s_%(id)s.%(ext)s"),
        *urls,
    ]
    return subprocess.call(command)


async def async_main() -> int:
    parser = argparse.ArgumentParser(description="Random-tag search and download a video batch.")
    parser.add_argument(
        "words",
        nargs="*",
        help="Tag initials or words. The first character is used for api.video.tags(...).",
    )
    parser.add_argument(
        "--pages",
        type=int,
        default=3,
        help="Search result pages to inspect per term.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Maximum matching videos to select.",
    )
    parser.add_argument(
        "--tags-per-search",
        type=int,
        default=5,
        help="Number of random tags to sample for each search.",
    )
    parser.add_argument(
        "--min-views",
        type=int,
        default=0,
        help="Skip videos below this view count.",
    )
    parser.add_argument(
        "--ordering",
        choices=("featured", "newest", "mostviewed", "rating"),
        default="newest",
        help="Search ordering.",
    )
    parser.add_argument(
        "--period",
        choices=("weekly", "monthly", "alltime"),
        default=None,
        help="Optional period filter used by some orderings.",
    )
    parser.add_argument(
        "--output-dir",
        default=Path("downloads"),
        type=Path,
        help="Directory where videos will be saved.",
    )
    parser.add_argument(
        "--archive",
        default=Path("downloaded.txt"),
        type=Path,
        help="yt-dlp archive file used to skip previously downloaded videos.",
    )
    parser.add_argument(
        "--url-log",
        default=Path("last_selected_urls.txt"),
        type=Path,
        help="File where selected URLs are written before download.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Search and print selected videos without downloading.",
    )
    args = parser.parse_args()

    words = parse_words(args.words)
    if not words:
        raise SystemExit("Pass at least one tag initial or word, for example: python3 daily_download.py f")

    videos = await search_videos(
        words,
        pages=args.pages,
        limit=args.limit,
        ordering=args.ordering,
        period=args.period,
        min_views=args.min_views,
        tags_per_search=args.tags_per_search,
    )

    write_url_file(args.url_log, videos)

    print(f"Selected {len(videos)} video(s):")
    for index, video in enumerate(videos, start=1):
        print(f"{index}. {video.title} | views={video.views} | id={video.video_id}")
        print(f"   {video.url}")

    if args.dry_run:
        return 0

    return download_videos(
        [str(video.url) for video in videos],
        output_dir=args.output_dir,
        archive=args.archive,
        max_downloads=args.limit,
    )


def main() -> int:
    return asyncio.run(async_main())


if __name__ == "__main__":
    raise SystemExit(main())
