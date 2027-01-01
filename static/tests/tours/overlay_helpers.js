/** @odoo-module **/

// Waits for the "please wait" overlay with this text. A tour step cannot target it (the engine looks
// for no trigger while `.o_blockUI` is up), and a fixed wait fails when the screen is slow to show it.
export async function waitForOverlay(text, timeout = 8000) {
    const end = Date.now() + timeout;
    while (Date.now() < end) {
        if (document.querySelector(".o_blockUI .o_message")?.textContent.includes(text)) {
            return;
        }
        await new Promise((resolve) => setTimeout(resolve, 50));
    }
    throw new Error(`The overlay "${text}" was not shown`);
}
