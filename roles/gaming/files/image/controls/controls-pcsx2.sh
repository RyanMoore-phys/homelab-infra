#!/bin/sh
# Managed by Ansible (gaming role). A "Controls" entry in the games menu: opens
# PCSX2 (PS2) settings, including Controllers, without a game.
# The settings are kept on the games share; closing it returns to the menu.
exec pcsx2-qt
