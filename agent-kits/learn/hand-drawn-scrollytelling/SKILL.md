---
name: hand-drawn-scrollytelling
description: >-
  Build interactive, hand-drawn, notebook-style scrollytelling web explainers
  that animate SVG sketches step-by-step as the user scrolls. Use whenever the
  user asks for a scrollytelling explainer, interactive visual story,
  hand-drawn diagram page, animated notebook explainer, or wants to explain a
  concept or architecture in the style of the Freehand article.
user-invocable: true
---

# Hand-Drawn Scrollytelling Explainer (`hand-drawn-scrollytelling`)

Create single-file interactive web apps that explain technical concepts or architectures in a warm, hand-drawn, graph-paper notebook aesthetic where illustrations draw themselves in real time as the user scrolls. Render through the host's live web canvas tool (such as `web_code_canvas:generate_web_app` or an interactive HTML preview) when available, or write a self-contained `.html` file on disk otherwise.

## When to Use

- The user asks for a "scrollytelling" explainer or interactive visual guide.
- The user wants an explanation in the "Freehand" or "hand-drawn notebook" style.
- The user wants to visualize a before-and-after problem, architecture shift, or step-by-step workflow with animated sketches.

## Core Design & Visual Rules

1. **Graph-Paper Notebook Canvas**:
   - Use a subtle light-gray CSS grid background (`linear-gradient` 24px squares) on off-white/white paper (`#fcfcfc`).
   - Pair a casual handwritten Google Font (e.g., `Caveat` or `Patrick Hand`, with cursive/handwriting system fallback) for headers, labels, and callouts with a clean, readable serif or sans-serif font (e.g., `Lora` or `Inter`, with system fallback) for short explanatory paragraphs.
   - Highlight section headers with a soft yellow marker stroke behind the text (`linear-gradient` or tilted SVG highlight).

2. **Three-Act Narrative Arc**:
   - **Act 1 (The Old Way / Baseline)**: Show the starting state or simple system with a personified character (e.g., a cute boxy character with stick arms and a face).
   - **Act 2 (The Friction / Cage)**: Show what happens when constraints, rules, or complexity pile up. Use red ink (`#d94e4e`) for traps, bars, bottlenecks, or warnings.
   - **Act 3 (The Breakthrough / Clean Solution)**: Show the simplified, liberated, or improved system with green/blue/purple accents, happy expressions, and clean data flow.

3. **Scroll-Driven Line Drawing (Scrollytelling)**:
   - Make the central illustration sticky in the viewport while narrative cards scroll past it (or animate each section's SVG as it enters the viewport).
   - Animate SVG `<path>`, `<rect>`, `<circle>`, and `<line>` elements using `stroke-dasharray` and `stroke-dashoffset` tied to scroll progress (via `IntersectionObserver` and `window.scrollY` / scroll listeners) so the lines visibly draw themselves like a pen on paper.
   - Include step indicator dots (e.g., `• • • •`) and a subtle `keep scrolling ↓` cue.

4. **Plain, Bite-Sized Copy**:
   - Keep every scroll step punchy: a 3-to-6-word handwritten title and 1-to-2 short sentences underneath. Avoid walls of text.
   - Ground technical parts in plain, everyday metaphors first before naming components.

## Execution Steps

1. **Outline the Storyboard**: Map the user's topic into 4 to 6 scroll beats following the Three-Act Narrative Arc (Problem -> Friction -> Shift -> Architecture/Flow -> Payoff).
2. **Draft Self-Drawing SVGs**: Create clean, slightly organic SVG illustrations (using rounded corners, hand-drawn-style paths, and expressive faces/icons) with `pathLength="100"` so `stroke-dashoffset` animations are predictable across all shapes.
3. **Build the Interactive Web App**: Produce a complete, self-contained HTML/CSS/JS implementation featuring smooth scroll-linked SVG drawing, responsive mobile-friendly layout, and optional click-to-replay or step-jump controls. Deliver it via the host's web canvas tool (`web_code_canvas:generate_web_app` when available) or save it as a standalone `.html` file.
4. **Verify**: Confirm that the app renders cleanly, uses no external broken image links, and animates smoothly on scroll.

## Gotchas

- Never use static image placeholders or external image URLs; draw all diagrams, icons, and highlights using inline SVG and CSS.
- Ensure SVG strokes use `pathLength="100"` and `stroke-dasharray="100"` so JavaScript scroll math stays simple and accurate without calling `getTotalLength()` on hidden elements.
- Make sure text remains readable on mobile screens by keeping the sticky canvas compact (around 40–45vh on mobile, or side-by-side on desktop).
