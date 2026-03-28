# Design System Specification: Tactical HUD Intelligence Interface

## 1. Overview & Creative North Star

### The Creative North Star: "The Kinetic Observer"
This design system is engineered for high-stakes environments where information density and rapid cognitive processing are paramount. It rejects the soft, approachable aesthetics of consumer software in favor of **"The Kinetic Observer"**—a philosophy rooted in precision, urgency, and technical authority. 

The interface is built to feel like a high-end military command center (SITREP), moving beyond a standard dashboard into a specialized digital tool. We break the "template" look by utilizing:
- **Intentional Asymmetry:** Information is weighted toward mission-critical vectors rather than balanced for visual comfort.
- **Data Scarcity vs. Abundance:** Using vast "dark" space to isolate hyper-dense data clusters.
- **Zero-Radius Architecture:** A strict "No Rounding" policy to maintain a sharp, industrial feel.

## 2. Colors

The color palette is anchored in an ultra-dark spectrum to minimize eye fatigue during long-duration surveillance, punctuated by neon functional accents.

### Surface & Neutral Roles
- **Background (`#111417`):** The foundational void. Everything emerges from here.
- **Surface Tiers:** Use `surface_container_lowest` (`#0c0e12`) for the base map or main workspace, and `surface_container_highest` (`#323539`) for floating tactical panels.

### Accent & Status Roles
- **Primary (Cyan/Neon):** `primary` (`#c3f5ff`) and `primary_fixed_dim` (`#00daf3`). Reserved for active selection and mission-critical navigation.
- **Secondary (Amber/Warning):** `secondary` (`#ffcf8f`). Used for caution, persistent alerts, and secondary data streams.
- **Tertiary/Error (Red/Danger):** `on_tertiary_container` (`#b4002b`). Used exclusively for "Threat: Critical" states and active combat indicators.

### The "No-Line" Rule
Traditional 1px solid borders for sectioning are strictly prohibited. Boundaries must be defined through:
1.  **Background Shifts:** Distinguish the sidebar from the map by transitioning from `surface` to `surface_container_low`.
2.  **Tonal Transitions:** Use 1-2 step shifts in the surface hierarchy to define functional regions.

### Signature Textures & Glow
To provide "soul" to the technical interface, use **Subtle Glows**. Elements using the `primary_fixed_dim` or `secondary_fixed_dim` tokens should have a 2px-4px outer glow at 30% opacity to mimic a self-illuminated phosphor display.

## 3. Typography

The system utilizes a dual-font strategy to balance technical grit with high-speed legibility.

- **Headline/Display (Space Grotesk):** A high-character sans-serif with technical proportions. Use `display-sm` (`2.25rem`) for telemetry totals and `headline-sm` (`1.5rem`) for sector titles.
- **Body/System (Inter):** A neutral, highly legible face. Use `body-sm` (`0.75rem`) for intelligence feeds and `label-md` (`0.75rem`) for status readouts.

### Hierarchy for Brand Identity
The typography conveys a "Sitrep" feel by using **all-caps** for labels and headers, combined with the `label-sm` token (`0.6875rem`) for metadata. This creates a compact, data-rich density typical of professional aerospace and military hardware.

## 4. Elevation & Depth

In this system, depth is not "pretty"—it is functional. We use Tonal Layering to define the priority of information.

### The Layering Principle
- **Tier 0 (Map/Video):** `surface_container_lowest`. The literal bottom of the stack.
- **Tier 1 (Main UI Elements):** `surface`.
- **Tier 2 (Overlays/Modals):** `surface_container_highest`.

### Ambient Shadows & "Ghost Borders"
- **Shadows:** Standard drop shadows are forbidden. If a panel needs to "float" over a map, use a `primary_tint` shadow with a 20px blur at 5% opacity. It should look like the panel's own glow is hitting the surface behind it.
- **The Ghost Border:** For containment of dense data, use the `outline_variant` token (`#3b494c`) at **20% opacity**. This creates a "barely-there" suggestion of a container without breaking the dark-mode immersion.

### Glassmorphism
Apply `backdrop-blur` (8px-12px) to overlays using `surface_container` tokens at 80% opacity. This ensures that tactical markers on the map remain partially visible even when a data card is positioned over them.

## 5. Components

### Tactical Buttons
- **Primary:** Sharp corners (0px). `on_primary_container` background with `primary` text. Add a 1px `primary` top-border to mimic a "lit" physical switch.
- **Tertiary:** Transparent background, `outline` ghost border, text in `on_surface_variant`. 

### Specialized Data Cards
- **Construction:** Use `surface_container_low`. No dividers.
- **Header:** Use `label-sm` in `secondary_fixed` for the category (e.g., "INTEL NEWS").
- **Spacing:** Use `spacing-3` (0.6rem) for internal padding to maintain a "compact/high-density" feel.

### Status Indicators (Chips)
- **Design:** Rectangular boxes with 1px borders using the functional color (e.g., `error` for critical threats).
- **Behavior:** Indicators should flicker or pulse (1.5s ease-in-out) when in a "Critical" or "Active" state.

### Map Markers
- **Styling:** Use geometric primitives (triangles for aircraft, squares for bases).
- **Interaction:** On hover, a marker should trigger a "Ghost Border" callout box showing immediate telemetry using `body-sm` typography.

### Input Fields
- **State:** Underline-only (using `outline` token). No full-box containment. 
- **Focus:** Transition underline to `primary_fixed_dim` with a subtle glow.

## 6. Do's and Don'ts

### Do:
- **Do** maintain a strict 0px border radius on everything. Sharp corners equal precision.
- **Do** use `spacing-1` and `spacing-2` for tight data clusters to maximize "above-the-fold" information.
- **Do** use color sparingly. 90% of the UI should be neutrals; neon colors are for *actionable* or *changing* data only.

### Don't:
- **Don't** use 100% opaque borders to separate list items; use a 0.1rem gap (`spacing-0.5`) of the background color instead.
- **Don't** use standard "Material Design" blue. Only use the provided `primary` (Cyan) or `secondary` (Amber) tokens.
- **Don't** use large icons. Icons should be functional, tiny (14px-16px), and accompanied by text labels where possible.