/** @odoo-module **/

// The codes of a photo of a label, read in the browser: unlike the live camera, it works without HTTPS.
//
// Odoo has no reader for a photo: its BarcodeVideoScanner takes one single code from a video, and the
// browser's own BarcodeDetector does not exist on Windows or Linux. This uses the ZXing library that
// Odoo carries, line by line, because a box has about eight codes and ZXing stops at the first one.
import { loadJS } from "@web/core/assets";

const MAX_SIDE = 2400;
// Of the photo that is kept: enough to read the label again.
const KEPT_SIDE = 1600;
const ROW_STEP = 4;
// The check digit of a code lets one wrong reading out of a hundred through: a real one is seen on
// several lines of the photo.
const MIN_ROWS = 2;
const QUIET_PIXELS = 20;
// A line crosses a whole code only when the photo is less than some 5 degrees off.
const STRAIGHT = [0, 90];
const CROOKED = [12, -12, 102, 78, 24, -24, 114, 66];
const REFINE = 7;

export class LabelPhotoError extends Error {
    name = "LabelPhotoError";
}

async function openPhoto(file) {
    try {
        return await createImageBitmap(file);
    } catch {
        throw new LabelPhotoError();
    }
}

function drawPhoto(bitmap, degrees, side = MAX_SIDE) {
    const angle = (degrees * Math.PI) / 180;
    const scale = Math.min(1, side / Math.max(bitmap.width, bitmap.height));
    const [width, height] = [bitmap.width * scale, bitmap.height * scale];
    const [sin, cos] = [Math.abs(Math.sin(angle)), Math.abs(Math.cos(angle))];
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(width * cos + height * sin);
    canvas.height = Math.round(width * sin + height * cos);
    const context = canvas.getContext("2d", { willReadFrequently: true });
    // The thinnest bars of a long code are lost otherwise.
    context.imageSmoothingQuality = "high";
    context.fillStyle = "white";
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.translate(canvas.width / 2, canvas.height / 2);
    context.rotate(angle);
    context.drawImage(bitmap, -width / 2, -height / 2, width, height);
    return canvas;
}

function toLuminance(ZXing, { width, height }, context) {
    const { data } = context.getImageData(0, 0, width, height);
    const gray = new Uint8ClampedArray(width * height);
    for (let pixel = 0; pixel < gray.length; pixel++) {
        const offset = pixel * 4;
        gray[pixel] = (306 * data[offset] + 601 * data[offset + 1] + 117 * data[offset + 2]) >> 10;
    }
    return new ZXing.RGBLuminanceSource(gray, width, height);
}

/** Each code of one line of the photo. ZXing only finds the code a line starts with, so it is given
 *  the line from each white margin on. */
function readRow(ZXing, reader, row, found) {
    const size = row.getSize();
    let position = 0;
    while (position < size) {
        const start = row.getNextSet(position);
        if (start >= size) {
            return;
        }
        const end = row.getNextUnset(start);
        if (position === 0 || start - position >= 3 * (end - start)) {
            const part = new ZXing.BitArray(size - start + QUIET_PIXELS);
            for (let x = start; x < size; x++) {
                if (row.get(x)) {
                    part.set(x - start + QUIET_PIXELS);
                }
            }
            try {
                found.add(reader.decodeRow(0, part, null).getText());
            } catch {
                // No code starts here.
            }
        }
        position = end;
    }
}

function readBarcodes(ZXing, source, height) {
    const reader = new ZXing.Code128Reader();
    const bitmap = new ZXing.BinaryBitmap(new ZXing.GlobalHistogramBinarizer(source));
    const rowsByCode = new Map();
    for (let y = 0; y < height; y += ROW_STEP) {
        let row;
        try {
            row = bitmap.getBlackRow(y, null);
        } catch {
            continue; // A line without contrast.
        }
        const found = new Set();
        readRow(ZXing, reader, row, found);
        row.reverse();
        readRow(ZXing, reader, row, found);
        for (const code of found) {
            rowsByCode.set(code, (rowsByCode.get(code) || 0) + 1);
        }
    }
    return [...rowsByCode].filter(([, rows]) => rows >= MIN_ROWS).map(([code]) => code);
}

function readQr(ZXing, source) {
    const reader = new ZXing.QRCodeReader();
    const bitmap = new ZXing.BinaryBitmap(new ZXing.HybridBinarizer(source));
    try {
        return [reader.decode(bitmap, new Map([[ZXing.DecodeHintType.TRY_HARDER, true]])).getText()];
    } catch {
        return [];
    }
}

/**
 * @param {Blob} file
 * @returns {Promise<string[]>} the text of every barcode and of the QR code, without repeating them
 */
export async function readLabelPhoto(file) {
    await loadJS("/web/static/lib/zxing-library/zxing-library.js");
    const ZXing = window.ZXing;
    const bitmap = await openPhoto(file);
    const codes = new Set();
    /** How many codes the photo shows when turned these degrees. */
    const look = async (degrees) => {
        // Lets the browser breathe between one try and the next.
        await new Promise((resolve) => setTimeout(resolve));
        const image = drawPhoto(bitmap, degrees);
        const source = toLuminance(ZXing, image, image.getContext("2d"));
        const found = readBarcodes(ZXing, source, image.height);
        const qr = degrees === 0 ? readQr(ZXing, source) : [];
        [...found, ...qr].forEach((code) => codes.add(code));
        return found.length;
    };
    try {
        const [straight, turned] = [await look(STRAIGHT[0]), await look(STRAIGHT[1])];
        let best = straight >= turned ? STRAIGHT[0] : STRAIGHT[1];
        if (!straight && !turned) {
            best = null;
            for (const degrees of CROOKED) {
                if (await look(degrees)) {
                    best = degrees;
                    break;
                }
            }
        }
        if (best !== null) {
            // The longest codes are the first ones lost in a photo that is a little crooked.
            await look(best + REFINE);
            await look(best - REFINE);
        }
    } finally {
        bitmap.close();
    }
    return [...codes];
}

/**
 * @param {Blob} file
 * @returns {Promise<string>} the photo in base64, no bigger than what is worth keeping
 */
export async function reducePhoto(file) {
    const bitmap = await openPhoto(file);
    try {
        return drawPhoto(bitmap, 0, KEPT_SIDE).toDataURL("image/jpeg", 0.85).split(",")[1];
    } finally {
        bitmap.close();
    }
}
