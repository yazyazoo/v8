"""Utility per serializzare e deserializzare elementi XML in strutture JSON-friendly."""

from __future__ import annotations

from typing import Any, Dict, Optional

from lxml import etree

JsonDict = Dict[str, Any]


def element_to_dict(elem: Optional[etree._Element]) -> Optional[JsonDict]:
    """Converte ricorsivamente un elemento lxml in un dict serializzabile."""
    if elem is None:
        return None
    return {
        "tag": elem.tag,
        "attributes": {key: value for key, value in elem.attrib.items()},
        "text": elem.text or "",
        "tail": elem.tail or "",
        "children": [element_to_dict(child) for child in elem],
    }


def dict_to_element(node: Optional[JsonDict]) -> Optional[etree._Element]:
    """Ricostruisce un elemento lxml a partire dalla rappresentazione a dict."""
    if not node:
        return None
    element = etree.Element(node.get("tag", ""), attrib=dict(node.get("attributes", {})))
    text = node.get("text")
    if text:
        element.text = text
    for child in node.get("children") or []:
        child_element = dict_to_element(child)
        if child_element is not None:
            element.append(child_element)
    tail = node.get("tail")
    if tail:
        element.tail = tail
    return element
