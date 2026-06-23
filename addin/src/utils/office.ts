/**
 * Office.js utility helpers for the 8D Assistant add-in.
 *
 * Wraps common Office.js operations with error handling
 * and type safety.
 */

/* global PowerPoint, Office */

/**
 * Extract all text content from the currently active slide.
 *
 * Iterates through all shapes with text frames and concatenates
 * their text content.
 *
 * @returns The combined text from all shapes on the active slide.
 */
export async function getActiveSlideText(): Promise<string> {
  // Try the PowerPoint-specific API first, fall back to the common Document API
  try {
    const text = await getSlideTextViaPowerPointApi();
    if (text) return text;
  } catch (error) {
    console.warn("PowerPoint API slide read failed, trying Document API:", error);
  }

  try {
    return await getSlideTextViaDocumentApi();
  } catch (error) {
    console.error("All slide text reading methods failed:", error);
    return "";
  }
}

/**
 * Read slide text using the PowerPoint-specific JavaScript API.
 * Loads shapes one at a time to avoid deep-path loading issues.
 */
async function getSlideTextViaPowerPointApi(): Promise<string> {
  return await PowerPoint.run(async (context) => {
    const slides = context.presentation.getSelectedSlides();
    slides.load("items");
    await context.sync();

    if (slides.items.length === 0) return "";

    const slide = slides.items[0];
    const shapes = slide.shapes;
    shapes.load("items");
    await context.sync();

    const textParts: string[] = [];
    for (const shape of shapes.items) {
      try {
        const textFrame = shape.textFrame;
        const textRange = textFrame.textRange;
        textRange.load("text");
        await context.sync();
        if (textRange.text) {
          textParts.push(textRange.text);
        }
      } catch {
        // Shape has no text frame (image, chart, etc.) — skip
      }
    }
    return textParts.join("\n");
  });
}

/**
 * Read slide text using the common Office Document API (getSelectedDataAsync).
 * Works more broadly across Office versions.
 */
function getSlideTextViaDocumentApi(): Promise<string> {
  return new Promise((resolve) => {
    Office.context.document.getSelectedDataAsync(
      Office.CoercionType.SlideRange,
      (result: Office.AsyncResult<unknown>) => {
        if (result.status === Office.AsyncResultStatus.Succeeded && result.value) {
          const slideRange = result.value as { slides?: Array<{ title?: string; index?: number }> };
          if (slideRange.slides && slideRange.slides.length > 0) {
            const titles = slideRange.slides
              .map((s) => s.title || "")
              .filter(Boolean);
            resolve(titles.join("\n"));
          } else {
            resolve("");
          }
        } else {
          resolve("");
        }
      }
    );
  });
}

/**
 * Insert text content into the currently active slide as a new text box.
 *
 * Used for inserting AI-suggested drafts after user confirmation.
 *
 * @param text - The text content to insert.
 */
export async function insertTextIntoSlide(text: string): Promise<void> {
  try {
    await PowerPoint.run(async (context) => {
      const slides = context.presentation.getSelectedSlides();
      slides.load("items");
      await context.sync();

      if (slides.items.length === 0) return;

      const slide = slides.items[0];
      slide.shapes.addTextBox(text, {
        left: 50,
        top: 50,
        width: 600,
        height: 200,
      });
      await context.sync();
    });
  } catch (error) {
    console.error("Failed to insert into slide:", error);
    throw error;
  }
}

/**
 * Get the current slide index (1-based).
 *
 * @returns The slide number of the currently active slide.
 */
export async function getCurrentSlideIndex(): Promise<number> {
  try {
    return await PowerPoint.run(async (context) => {
      const slides = context.presentation.getSelectedSlides();
      slides.load("items");
      await context.sync();

      if (slides.items.length === 0) return 1;

      const allSlides = context.presentation.slides;
      allSlides.load("items");
      await context.sync();

      const selectedId = slides.items[0].id;
      const index = allSlides.items.findIndex((s) => s.id === selectedId);
      return index >= 0 ? index + 1 : 1;
    });
  } catch {
    return 1;
  }
}

/**
 * Register a handler that fires when the selected slide changes.
 *
 * @param callback - Called with no arguments whenever the active slide changes.
 * @returns Cleanup function that removes the handler; call on unmount.
 */
export function onSlideSelectionChanged(callback: () => void): () => void {
  try {
    Office.context.document.addHandlerAsync(
      Office.EventType.DocumentSelectionChanged,
      callback
    );
  } catch (error) {
    console.error("Failed to register slide change handler:", error);
  }
  return () => {
    try {
      Office.context.document.removeHandlerAsync(
        Office.EventType.DocumentSelectionChanged,
        { handler: callback }
      );
    } catch (error) {
      console.error("Failed to remove slide change handler:", error);
    }
  };
}

/**
 * Get the entire PPTX file as a base64-encoded string.
 *
 * Uses Office.context.document.getFileAsync to read the compressed
 * file in chunks and assemble the full base64 content.
 *
 * @returns Base64-encoded PPTX file content.
 */
export function getFileAsBase64(): Promise<string> {
  return new Promise((resolve, reject) => {
    Office.context.document.getFileAsync(
      Office.FileType.Compressed,
      { sliceSize: 65536 },
      (result) => {
        if (result.status !== Office.AsyncResultStatus.Succeeded || !result.value) {
          reject(new Error("Failed to get file: " + result.error?.message));
          return;
        }
        const file = result.value;
        const sliceCount = file.sliceCount;
        const slices: string[] = [];
        let slicesRead = 0;

        const readSlice = (index: number) => {
          file.getSliceAsync(index, (sliceResult) => {
            if (sliceResult.status !== Office.AsyncResultStatus.Succeeded || !sliceResult.value) {
              file.closeAsync();
              reject(new Error("Failed to read slice " + index));
              return;
            }
            // sliceResult.value.data is a Uint8Array-like
            const data = sliceResult.value.data;
            // Convert to base64
            let binary = "";
            const bytes = new Uint8Array(data);
            for (let i = 0; i < bytes.length; i++) {
              binary += String.fromCharCode(bytes[i]);
            }
            slices.push(binary);
            slicesRead++;

            if (slicesRead === sliceCount) {
              file.closeAsync();
              const fullBinary = slices.join("");
              resolve(btoa(fullBinary));
            } else {
              readSlice(index + 1);
            }
          });
        };
        readSlice(0);
      }
    );
  });
}
