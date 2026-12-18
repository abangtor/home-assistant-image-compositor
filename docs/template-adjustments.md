# Graphical editing of templated objects

Objects with Jinja text, local image/SVG paths, icon names or styles can use their
resolved native-grid snapshot for graphical controls. Source templates remain live;
changing only width/rotation/position does not bake text, artwork or style values.
As with templated parent geometry, these controls require a current snapshot token
and state revision. A state/source change can reject Preview/Save with the draft
retained. Refresh and repeat against a current snapshot rather than blindly retry.

## Expressions in the controlled field

If Left/Top, Width or Rotation itself is templated, pointer-down asks permission to
**adjust the expression while preserving its original Jinja**. Declining does not
start a gesture or change the draft. Consent alone does not save anything.

| Control | Preserved expression adjustment | Restrictions |
| --- | --- | --- |
| Move | Add a local pixel offset for numeric results, or percentage-point offset for percentage results | Both axes must support graphical adjustment; only changed axes get overrides. Roots with templated coordinates also get a Move handle. |
| Resize | Multiply the original numeric/percentage width by a calibrated factor | Uses the resolved logical width, not the rounded raster or visible crop. A currently `auto` templated width stays inspector-only. Future `auto` results remain `auto`. |
| Rotate | Add an angle offset to the original numeric expression | Standard fixed-raster rotation/clipping; full-turn equivalence remains handled by the renderer. |

Numeric versus percentage output is detected **each time** the wrapper renders,
so a state-driven expression can switch units. The expression evaluates once per
wrapper render. Invalid future numeric output still fails HA validation; it does
not silently become zero. Width limits and normal renderer/schema checks still
apply after adjustment.

Only a single expression (`{{ ... }}`), optionally followed by a literal `%`, is
supported for the *controlled* field. Statement blocks, multiple expressions and
additional output text retain inspector-only editing for that control. Unaffected
controls remain available. For example, an unsupported Rotation expression does
not block Move/Resize. Animated tracks retain the frame editor's separate control
restrictions; wrapping a template never bypasses a tracked-property restriction.

## Storage, repeated edits and reset

The helper property override contains a recognizable Jinja wrapper with a bounded
base64 JSON comment header and executable body. The header is not authority: the
backend validates the original expression and requires exact reconstruction of the
entire body. Later gestures rebase its cumulative offsets/factor rather than nest
wrappers. Do not edit this header manually; use the inspector for custom Jinja.
Source YAML, include files and component libraries remain untouched. Reset removes
the object override and restores source behavior. New copies retain their normal
explicit snapshot semantics.

| Bound | Limit |
| --- | --- |
| Original expression | 4096 UTF-8 bytes |
| Generated wrapper | 16384 UTF-8 bytes |
| Cumulative pixel / percentage-point offset | Absolute value at most 1,000,000 |
| Cumulative width multiplier | 1e-12 through 1e12, finite |
| Supported template-control metadata | 16 KiB/object, shared 256 KiB in normal editor model |

Absolute resolved rotation values above1e9 stay inspector-only to avoid losing
small offsets to floating-point precision. Ordinary property/scene storage budgets
may reject a wrapper before those maximums.
No-op template resizing/rotation and pointer cancellation preserve the previous
expression exactly. Graphical guards remain attached through mixed manual edits;
saving a mixed draft cannot silently bypass snapshot freshness. Manual inspector
editing without graphical history keeps its existing behavior.


These adjustments work in [frozen animation poses](animation-editor.md) too, using
the selected sample's dimensions. Track-controlled base properties remain read-only. Explicit frozen track endpoint
mode supports these expression adjustments too (0.46); see the frame guide. Non-pose canvas guards freshly remeasure assets
before/after candidate rendering, so replacing an image/font/SVG at the same path
cannot preserve stale intrinsic dimensions. [Complete reference](configuration.md).
