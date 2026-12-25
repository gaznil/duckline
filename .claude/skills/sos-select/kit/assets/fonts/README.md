Put `Inter-SemiBold.woff2` and `JetBrainsMono-Medium.woff2` here (both SIL Open Font License 1.1,
from rsms.me/inter and jetbrains.com/lp/mono).
Easy source: `npm pack @fontsource/inter @fontsource/jetbrains-mono`, then from the archives' `files/` take
`inter-latin-600-normal.woff2` and `jetbrains-mono-latin-500-normal.woff2` and give them the two names above. They are not committed; without them the system font is used.
For another script, add its open-licence font here, give it an `@font-face` in `../select.css` and name it after
`"Inter"` in `--sans` and `--mono`.
