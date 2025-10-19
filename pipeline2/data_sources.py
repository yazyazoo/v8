"""Gestione delle sorgenti esterne: download, decompressione e parsing streaming."""

from __future__ import annotations

import gzip
import logging
import os
import shutil
from typing import Iterator, List, Sequence, Tuple

from lxml import etree

from .xml_utils import element_to_dict

FeedSpec = Tuple[str, str]
FeedFile = Tuple[str, str]


def download_feed(url: str, dest_path: str, logger: logging.Logger, timeout: int = 30) -> str:
    """Scarica un feed .gz sul filesystem locale."""
    import requests  # import locale per velocizzare gli start-up

    logger.info("Scarico %s -> %s", url, dest_path)
    response = requests.get(url, stream=True, timeout=timeout)
    response.raise_for_status()
    with open(dest_path, "wb") as file_handle:
        for chunk in response.iter_content(1024 * 64):
            if chunk:
                file_handle.write(chunk)
    return dest_path


def decompress_gz(src_path: str, dest_path: str, logger: logging.Logger) -> str:
    """Decomprime un archivio gzip in un file XML temporaneo."""
    logger.info("Decomprimo %s -> %s", src_path, dest_path)
    with gzip.open(src_path, "rb") as gz_handle, open(dest_path, "wb") as out_handle:
        shutil.copyfileobj(gz_handle, out_handle)
    return dest_path


def iterparse_channels_and_programmes(xml_path: str) -> Iterator[Tuple[str, etree._Element]]:
    """Generatore che produce canali e programmi man mano che vengono letti."""
    context = etree.iterparse(xml_path, events=("end",), recover=True)
    for _event, element in context:
        if element.tag == "channel":
            yield "channel", element
            element.clear()
        elif element.tag == "programme":
            yield "programme", element
            element.clear()
    del context


def prepare_feeds(
    feeds: Sequence[FeedSpec],
    out_dir: str,
    logger: logging.Logger,
) -> Tuple[List[FeedFile], dict]:
    """Scarica e decomprime tutte le sorgenti, restituendo elenco file e il root <tv>."""
    prepared: List[FeedFile] = []
    tv_raw = None
    for short_name, url in feeds:
        gz_path = os.path.join(out_dir, f"{short_name}.gz")
        xml_path = os.path.join(out_dir, f"{short_name}.xml")
        try:
            download_feed(url, gz_path, logger)
            decompress_gz(gz_path, xml_path, logger)
            try:
                os.remove(gz_path)
            except OSError:
                logger.warning("Impossibile eliminare %s", gz_path)
            prepared.append((short_name, xml_path))
        except Exception as exc:  # noqa: BLE001 - conserviamo il warning per la diagnostica
            logger.warning("Feed %s non disponibile: %s", url, exc)
            continue
    if prepared:
        # Utilizziamo il primo feed come sorgente del nodo radice per preservare i meta attributi.
        try:
            tree = etree.parse(prepared[0][1])
            root = tree.getroot()
            if root is not None and root.tag == "tv":
                tv_raw = element_to_dict(root)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Impossibile serializzare il nodo tv: %s", exc)
    return prepared, tv_raw or {}
