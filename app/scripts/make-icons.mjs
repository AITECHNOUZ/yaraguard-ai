// assets/logo.svg dan @capacitor/assets uchun PNG manbalarini yasaydi (CI da ishlaydi).
import sharp from "sharp";
import { readFileSync } from "node:fs";

const logo = readFileSync(new URL("../assets/logo.svg", import.meta.url));
const BG = "#0B4F4E";
const bgSvg = (w, h) => Buffer.from(
  `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}"><defs><radialGradient id="g" cx="50%" cy="20%" r="90%">` +
  `<stop offset="0" stop-color="#138583"/><stop offset=".6" stop-color="#0B4F4E"/><stop offset="1" stop-color="#082F2F"/></radialGradient></defs>` +
  `<rect width="100%" height="100%" fill="url(#g)"/></svg>`);
const logoPng = (size) => sharp(logo, { density: 1200 }).resize(size, size).png().toBuffer();

async function composite(file, w, h, logoSize, transparent = false) {
  const base = transparent
    ? sharp({ create: { width: w, height: h, channels: 4, background: { r: 0, g: 0, b: 0, alpha: 0 } } })
    : sharp(bgSvg(w, h));
  await base.composite([{ input: await logoPng(logoSize), gravity: "center" }]).png().toFile(file);
  console.log("yaratildi:", file);
}

await composite("assets/icon-only.png", 1024, 1024, 760);
await composite("assets/icon-foreground.png", 1024, 1024, 560, true);
await sharp(bgSvg(1024, 1024)).png().toFile("assets/icon-background.png");
await composite("assets/splash.png", 2732, 2732, 700);
await composite("assets/splash-dark.png", 2732, 2732, 700);
