# Boot logo

The picture at power-on, before the ROM's own splash, is drawn by LK from the **LOGO partition**
(card offset 0x5800000, 3 MiB). The installer copies it from your eMMC, so by default you see what
your Y2 showed before: the Innioasis logo, or a custom ROM's (Classy's, for example). You can
replace it with the stock logo or a picture of your own.

## What's inside

```sh
python3 tools/mklogo.py --base dumps/user96.bin --extract logo-images/
```

39 images. `00.png` is the logo LK shows at power-on and `38.png` the kernel's boot logo (the same
picture on stock firmware); the other full-screen ones are the charging screens, the small `.raw`
files battery digits and icons. Full-screen images are 480×360, 16-bit (RGB565).

## Use the stock Innioasis logo

A stock Innioasis firmware package has a `logo.bin`. Check it, then write it:

```sh
python3 tools/mklogo.py --check logo.bin
sudo tools/flash_logo.sh /dev/sdX logo.bin            # an existing card
sudo roms/reborn/install.sh /dev/sdX ... --logo logo.bin   # or while installing
```

## Your own picture

```sh
python3 tools/mklogo.py --base dumps/user96.bin --boot my-logo.png --bg black --out my-logo.bin
sudo tools/flash_logo.sh /dev/sdX my-logo.bin
```

The picture is scaled to fit 480×360 (aspect ratio kept) and centred on `--bg`; transparent areas
show the background. Only the boot logo (first and last image) changes; the charging screens stay
as they were. `--set N=picture.png` replaces any other full-screen image, e.g. a charging screen.
Making a picture needs Pillow (`python3-pillow`); checking and writing don't.

16-bit colour has 32 levels of red and blue and 64 of green: smooth gradients show bands, flat
colours and text look fine. Pick `--bg` to match your picture's edges.

Nothing can break: the logo is only a picture. To go back to your eMMC's original:

```sh
python3 tools/mklogo.py --base dumps/user96.bin --out original-logo.bin
sudo tools/flash_logo.sh /dev/sdX original-logo.bin
```
