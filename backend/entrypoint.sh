#!/bin/sh
# Старт от root только ради прав на том: базы, созданные прежней версией (от root), отдаём пользователю angel,
# затем сбрасываем привилегии и запускаем сервер.
set -eu
chown -R angel:angel /data
exec setpriv --reuid=angel --regid=angel --init-groups -- "$@"
