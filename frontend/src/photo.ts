// Makes a picked photo small before it's sent. Drawing it again also drops its location data.

export const MAX_PHOTOS = 4;
const MAX_CHARS = 850_000; // of base64, about 640 KB

/** A JPEG data URL. Throws when the browser can't open the file. */
export async function shrinkPhoto(file: File): Promise<string> {
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    for (let side = 1280; side >= 320; side /= 2) {
      const scale = Math.min(1, side / Math.max(img.naturalWidth, img.naturalHeight));
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(img.naturalWidth * scale));
      canvas.height = Math.max(1, Math.round(img.naturalHeight * scale));
      const draw = canvas.getContext("2d")!;
      draw.fillStyle = "#fff"; // behind see-through pictures
      draw.fillRect(0, 0, canvas.width, canvas.height);
      draw.drawImage(img, 0, 0, canvas.width, canvas.height);
      const data = canvas.toDataURL("image/jpeg", 0.8);
      if (data.startsWith("data:image/jpeg") && data.length <= MAX_CHARS) return data;
    }
    throw new Error("Photo is too big");
  } finally {
    URL.revokeObjectURL(url);
  }
}

export const base64Of = (dataUrl: string) => dataUrl.slice(dataUrl.indexOf(",") + 1);
