#!/usr/bin/env bash
cd "$(dirname "$0")"
exec distrobox enter media -- ~/musicplayer/.venv/bin/python ~/musicplayer/player.py
