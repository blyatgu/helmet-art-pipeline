#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# It expects a private MCP environment and is not exercised by tests or the CI template.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""Minimal async client for a locally spawned ``mcp-for-blender`` MCP server.

The original script hard-coded this machine's user profile and workspace path.
This reference copy resolves configuration from the environment instead:

    HELMET_UVX       executable for uvx (default: ``uvx`` found on PATH)
    HELMET_MCP_OUT   directory where returned image blocks are written
                     (default: current working directory)

Usage::

    python blender_mcp_call.py __list__
    python blender_mcp_call.py <tool-name> '<json arguments>'

``mcp-for-blender`` is a separate third-party GPL-3.0 project; it is not bundled
or redistributed here.  Installing/running it is subject to its own licence.
"""
import asyncio
import base64
import json
import os
import shutil
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

UVX = os.environ.get("HELMET_UVX") or shutil.which("uvx") or "uvx"
OUT_DIR = Path(os.environ.get("HELMET_MCP_OUT", "."))


async def main():
    params = StdioServerParameters(
        command=UVX,
        args=["mcp-for-blender"],
        env={**os.environ, "BLENDER_MCP_APPS": "1", "BLENDER_MCP_OPENAI_FORMS": "1"},
    )
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            name = sys.argv[1]
            arguments = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
            if name == "__list__":
                result = await session.list_tools()
                print(json.dumps([{"name": t.name, "description": t.description, "schema": t.inputSchema} for t in result.tools], ensure_ascii=False))
            else:
                result = await session.call_tool(name, arguments)
                for index, item in enumerate(result.content):
                    if getattr(item, "type", None) == "image":
                        OUT_DIR.mkdir(parents=True, exist_ok=True)
                        path = OUT_DIR / f"_mcp_view_{index}.png"
                        with open(path, "wb") as image_file:
                            image_file.write(base64.b64decode(item.data))
                        print("IMAGE_SAVED", path)
                print(json.dumps(result.model_dump(), ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
