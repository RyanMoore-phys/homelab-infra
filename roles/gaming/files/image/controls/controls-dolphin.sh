#!/bin/sh
# Managed by Ansible (gaming role). A "Controls" entry in the games menu: opens
# Dolphin (Wii and GameCube) settings, including Controllers, without a game.
# The settings are kept on the games share; closing it returns to the menu.
exec /opt/dolphin/bin/dolphin-emu
