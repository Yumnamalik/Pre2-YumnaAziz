# cnn_sobel_edges.py -- v1
"""
CNN task: edge detection with the Sobel operator.

Steps:
1. Load one image with clear edges and convert it to grayscale.
2. Apply the Sobel operator (a 3x3 edge-detection kernel) and save the
   edge image.
3. Change the kernel size (3x3 -> 5x5) and the stride (1 -> 2) and save
   two more edge images. One input image -> three output images.

What the three outputs show:
- Image 1: Sobel 3x3, stride 1 (sharp, detailed edges).
- Image 2: Sobel 5x5, stride 1 (smoother, thicker edges - a bigger
  kernel looks at a wider area, so fine detail is averaged out).
- Image 3: Sobel 3x3, stride 2 (same edges, but the output is half the
  size - a stride of 2 skips every second position, like downsampling).

Padding: by default the image is padded ("same") so the output keeps
the input size. With --padding valid no padding is added, so the output
shrinks: a 3x3 kernel makes 400x400 -> 398x398, a 5x5 kernel makes
400x400 -> 396x396, and stride 2 on top of that halves it again.
The script prints the before/after size of every output, so the size
change is visible for each variant.

Usage:
    python cnn_sobel_edges.py --image photo.jpg
    python cnn_sobel_edges.py            (no image: builds a test image
                                          with rectangles and a circle,
                                          so you can try it immediately)
Outputs go to the folder cnn_edges_output.
"""

import argparse
import os

import numpy as np
from PIL import Image, ImageDraw

# Sobel kernels: Gx finds vertical edges, Gy finds horizontal edges.
SOBEL_3X3_X = np.array([[-1, 0, 1],
                        [-2, 0, 2],
                        [-1, 0, 1]], dtype=np.float32)
SOBEL_3X3_Y = np.array([[-1, -2, -1],
                        [0, 0, 0],
                        [1, 2, 1]], dtype=np.float32)
SOBEL_5X5_X = np.array([[-2, -1, 0, 1, 2],
                        [-3, -2, 0, 2, 3],
                        [-4, -3, 0, 3, 4],
                        [-3, -2, 0, 2, 3],
                        [-2, -1, 0, 1, 2]], dtype=np.float32)
SOBEL_5X5_Y = np.array([[-2, -3, -4, -3, -2],
                        [-1, -2, -3, -2, -1],
                        [0, 0, 0, 0, 0],
                        [1, 2, 3, 2, 1],
                        [2, 3, 4, 3, 2]], dtype=np.float32)


def make_test_image(path, size=400):
    """A test image with clear edges: rectangles, a circle, a line."""
    img = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(img)
    draw.rectangle([40, 40, 180, 180], fill=255)
    draw.rectangle([220, 60, 360, 140], fill=180)
    draw.ellipse([220, 200, 360, 340], fill=220)
    draw.line([40, 340, 180, 220], fill=255, width=8)
    img.save(path)
    print(f"Built test image: {path}")
    return path


def convolve2d(image, kernel, stride=1, padding="same"):
    """Convolution with a stride, using NumPy windows (no OpenCV).

    padding="same": pad the borders so the output keeps the input size.
    padding="valid": no padding, so the output shrinks by (kernel - 1).
    """
    from numpy.lib.stride_tricks import sliding_window_view

    k = kernel.shape[0]
    if padding == "same":
        pad = k // 2
        padded = np.pad(image, pad, mode="edge")
    else:  # valid: no padding at all
        padded = image
    windows = sliding_window_view(padded, (k, k))
    windows = windows[::stride, ::stride]
    return np.sum(windows * kernel, axis=(2, 3))


def sobel_edges(gray, kernel_x, kernel_y, stride=1, padding="same"):
    """Sobel edge magnitude, scaled to 0-255 (uint8)."""
    gx = convolve2d(gray, kernel_x, stride, padding)
    gy = convolve2d(gray, kernel_y, stride, padding)
    magnitude = np.sqrt(gx * gx + gy * gy)
    top = magnitude.max()
    if top > 0:
        magnitude = magnitude / top * 255.0
    return magnitude.astype(np.uint8)


def main():
    parser = argparse.ArgumentParser(
        description="Sobel edge detection: one image, three outputs "
                    "(3x3 stride 1, 5x5 stride 1, 3x3 stride 2).")
    parser.add_argument("--image", default=None,
                        help="Path to an image with clear edges. "
                        "If omitted, a test image is built.")
    parser.add_argument("--output-dir", default="cnn_edges_output",
                        help="Folder for the output images.")
    parser.add_argument("--padding", choices=["same", "valid"],
                        default="same",
                        help="'same': pad the borders so the output keeps "
                        "the input size. 'valid': no padding, the output "
                        "shrinks by (kernel size - 1).")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    if args.image is None:
        image_path = os.path.join(args.output_dir, "test_image.png")
        make_test_image(image_path)
    else:
        image_path = args.image

    # Step 1: convert to grayscale (one channel, 0-255).
    gray_img = Image.open(image_path).convert("L")
    gray = np.asarray(gray_img, dtype=np.float32)
    print(f"Loaded {image_path}: grayscale size "
          f"{gray.shape[1]}x{gray.shape[0]}")

    gray_path = os.path.join(args.output_dir, "1_grayscale.png")
    gray_img.save(gray_path)

    # Step 2: the three variants - kernel size and stride change.
    # Before/after sizes are printed for every variant.
    in_h, in_w = gray.shape
    print(f"Input size (before): {in_w}x{in_h}  "
          f"(padding={args.padding})")
    variants = [
        ("2_sobel_3x3_stride1.png", SOBEL_3X3_X, SOBEL_3X3_Y, 1),
        ("3_sobel_5x5_stride1.png", SOBEL_5X5_X, SOBEL_5X5_Y, 1),
        ("4_sobel_3x3_stride2.png", SOBEL_3X3_X, SOBEL_3X3_Y, 2),
    ]
    for name, kx, ky, stride in variants:
        edges = sobel_edges(gray, kx, ky, stride, args.padding)
        out_path = os.path.join(args.output_dir, name)
        Image.fromarray(edges).save(out_path)
        print(f"Saved {out_path}: size after = "
              f"{edges.shape[1]}x{edges.shape[0]} "
              f"(was {in_w}x{in_h}, kernel {kx.shape[0]}x{kx.shape[0]}, "
              f"stride {stride})")

    # Step 3: one comparison figure with all four images.
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    titles = ["Grayscale (input)", "Sobel 3x3, stride 1",
              "Sobel 5x5, stride 1", "Sobel 3x3, stride 2"]
    paths = [gray_path] + [os.path.join(args.output_dir, v[0])
                           for v in variants]
    fig, axes = plt.subplots(2, 2, figsize=(10, 10))
    for ax, title, path in zip(axes.flat, titles, paths):
        ax.imshow(Image.open(path), cmap="gray")
        ax.set_title(title)
        ax.axis("off")
    fig.tight_layout()
    compare_path = os.path.join(args.output_dir, "comparison.png")
    fig.savefig(compare_path, dpi=120)
    plt.close(fig)
    print(f"Saved {compare_path}")
    print("Done. One input image -> three edge images.")


if __name__ == "__main__":
    main()
