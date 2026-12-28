# Illustrations

`banner.png` and `architecture.png` are the pages beside them, `banner.html` and `architecture.html`, captured at twice their size by a
headless browser:

```sh
msedge --headless --hide-scrollbars --force-device-scale-factor=2 --window-size=1200,300 --screenshot=banner.png file:///.../doc/img/banner.html
msedge --headless --hide-scrollbars --force-device-scale-factor=2 --window-size=960,650 --screenshot=architecture.png file:///.../doc/img/architecture.html
```

The `.jpg` files are frames of the engine, unretouched: `dusk --frame F.bmp --size 1280x720 --samples 32 --shot N` with N = 2 (skyline, used by
the banner), 3 (bridge) and 5 (portal), and the picture `prism` writes, 640x360.
