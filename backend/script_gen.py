"""AI script & structured visual storyboard generator tailored to:
- Curiosity Cutaway style (what-if curiosity hooks, layered cross-sections, slow-mo stress snaps)
- Anime Explained style (power systems, energy loops, real physics behind anime)
- Science of Stupid style (physics of fails: forces, trajectory arcs, wrong vs right)
Also proposes Short clips (`short_candidates`) to slice long videos into 9:16 YouTube Shorts.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

from pydantic import BaseModel, Field

from backend.config import settings


class FigureSpec(BaseModel):
    kind: str = Field(
        default="key_points",
        description=(
            "One of: title_card, flowchart, comparison_bar, chart_line, "
            "cycle_diagram, timeline, equation_steps, hierarchy_tree, "
            "force_diagram, trajectory_arc, versus_split, key_points, outro_card"
        ),
    )
    heading: str = ""
    subtitle: str = ""
    items: list[dict[str, Any]] = Field(default_factory=list)
    formula: str = ""
    x_label: str = ""
    y_label: str = ""
    caption_note: str = ""


class SceneSpec(BaseModel):
    id: int
    title: str
    narration: str
    visual_cue: str = ""
    figure: FigureSpec


class ShortCandidate(BaseModel):
    title: str
    hook: str = ""
    scene_ids: list[int] = Field(default_factory=list)


class Storyboard(BaseModel):
    title: str
    description: str
    tags: list[str]
    hook: str
    scenes: list[SceneSpec]
    short_candidates: list[ShortCandidate] = Field(default_factory=list)
    source: str = "gemini"


SYSTEM_PROMPT = """You are a viral educational YouTube director combining crisp visual storytelling
(cinematic curiosity cutaways, Science of Stupid physics explainers, and Anime Explained
deep dives) with clear animated FIGURES and storyboards.

Output STRICT JSON matching this exact schema (no markdown fences, no commentary):
{
  "title": "Curiosity-driven YouTube title (max 75 chars, no em dashes)",
  "description": "Engaging YouTube description with short summary and chapters (no em dashes)",
  "tags": ["tag1", "tag2", "tag3", "tag4", "tag5", "tag6"],
  "hook": "One sharp opening sentence that sparks curiosity immediately",
  "scenes": [
    {
      "id": 1,
      "title": "Short 2-5 word scene title",
      "narration": "Natural spoken narration (conversational, vivid, accurate, no markdown, no emojis, no em dashes)",
      "visual_cue": "One line describing the storyboard visual",
      "figure": {
        "kind": "roblox_obby_jump | roblox_speed_ramp | roblox_physics_fail | roblox_real_world_sim | title_card | cutaway_camera_dive | cutaway_cross_section | cutaway_heart_pressure | cutaway_slowmo_fracture | animated_swing_fail | animated_tipping_fail | animated_impact_recoil | animated_chain_reaction | flowchart | force_diagram | trajectory_arc | versus_split | comparison_bar | chart_line | cycle_diagram | timeline | equation_steps | hierarchy_tree | key_points | outro_card",
        "heading": "Figure headline",
        "subtitle": "Short clarifying line",
        "x_label": "Optional x-axis label for chart_line/trajectory_arc",
        "y_label": "Optional y-axis label for chart_line/trajectory_arc",
        "formula": "Optional formula string for equation_steps",
        "caption_note": "Optional concise takeaway label inside the figure",
        "items": [ ...see item schemas below... ]
      }
    }
  ],
  "short_candidates": [
    {
      "title": "Punchy vertical Short title #shorts (max 65 chars)",
      "hook": "One line describing why this slice works standalone",
      "scene_ids": [2, 3]
    }
  ]
}

Item schemas by figure kind:
- roblox_obby_jump: 24fps blocky sandbox avatar jumping across a studded obby gap showing live vertical velocity (STUDS/S), dashed trajectory arc, and Gravity vs Jump force arrows! items = []
- roblox_speed_ramp: 24fps blocky avatar racing down a neon studded ramp with speed streaks, live STUDS/S meter, wall impact spark burst, and stopping force arrow! items = []
- roblox_physics_fail: 24fps blocky avatar walking on a tipping plank over glowing lava blocks until Center of Mass crosses the pivot edge, torque tips it, and "-100 OOF!" pops! items = []
- roblox_real_world_sim: 24fps blocky avatar triggering a studded domino chain-reaction explaining a real-world system step by step (items = [{"year":"1","label":"Trigger"},{"year":"2","label":"Force"},{"year":"3","label":"Reaction"},{"year":"4","label":"Result"}])
- cutaway_camera_dive: CINEMATIC 24fps macro-to-micro zoom dive (1x -> 100x) through concentric cutaway layers with rushing particles and focus reticle (great for zooming into skin, materials, atoms, or mechanisms!). items = []
- cutaway_cross_section: CINEMATIC 24fps 3D-shaded layered cutaway slab compressing under load, stress glow blooming amber-coral, hairline cracks, camera shake, and crisp leader-line callouts! items = []
- cutaway_heart_pressure: CINEMATIC 24fps pulsing pressure chamber / organ cutaway with accelerating particles, live BPM counter (72 -> 185 BPM), and rolling ECG strip! items = []
- cutaway_slowmo_fracture: CINEMATIC 24fps 3D-lit beam/bone bending under load, glowing stress heatmap, crack warning, sudden SNAP! break, flying spark debris, and camera shake! items = []
- animated_swing_fail: TRUE 24fps articulated figure swinging on a pendulum, releasing mid-air, flying along a parabola with Gravity/Velocity arrows, and landing with impact shockwave (ideal for Science of Stupid swing/launch/jump fails!). items = []
- animated_tipping_fail: TRUE 24fps articulated figure tilting past its support base as Center of Mass (COM) crosses the edge and Torque spins it down (ideal for balance, chair, ladder, lean, or tipping fails!). items = []
- animated_impact_recoil: TRUE 24fps articulated figure hitting a barrier with shockwave rings, Action/Equal Recoil force vectors, and live Peak Force Meter (ideal for collisions, anime dashes, punches, or Newton's 3rd law!). items = []
- animated_chain_reaction: TRUE 24fps domino chain-reaction blocks tipping in sequence with glowing energy wave (items = [{"year":"0.1s","label":"Trigger"},{"year":"0.5s","label":"Buildup"},{"year":"1.2s","label":"Snap"},{"year":"2.0s","label":"Payoff"}])
- title_card: items = [{"label": "Core Tag", "detail": "Short promise"}] (1-3 items)
- flowchart: items = [{"label": "Step A", "detail": "Short 3-6 words"}, ...] (3-5 sequential nodes with arrows)
- force_diagram: items = [{"label": "Gravity", "direction": "down", "magnitude": 90, "detail": "Pulls mass down"}, {"label": "Momentum", "direction": "right", "magnitude": 75, "detail": "Carries forward"}, {"label": "Friction", "direction": "left", "magnitude": 45, "detail": "Slows slip"}, {"label": "Normal", "direction": "up", "magnitude": 65, "detail": "Surface push"}] (direction: up | down | left | right, 2-4 vectors)
- trajectory_arc: x_label, y_label, items = [{"label": "Expected Path", "role": "expected", "points": [{"x":0,"y":0},{"x":2,"y":3},{"x":4,"y":4},{"x":6,"y":3},{"x":8,"y":0}]}, {"label": "What Happens", "role": "actual", "points": [{"x":0,"y":0},{"x":1.5,"y":2.2},{"x":3,"y":1.5},{"x":4,"y":0}]}] (2 curves showing planned vs fail/actual path)
- versus_split: items = [{"label": "Wrong Move", "detail": "Short point 1; Short point 2", "role": "wrong"}, {"label": "Smart Physics", "detail": "Short point 1; Short point 2", "role": "right"}] (EXACTLY 2 items comparing Wrong vs Right, Myth vs Fact, or Anime vs Real Life)
- comparison_bar: items = [{"label": "Option A", "value": 82, "detail": "unit/note"}, ...] (3-5 items with numeric "value" > 0)
- chart_line: items = [{"x": 0, "y": 10, "label": "Start"}, ...] (4-8 numeric points showing a conceptual curve)
- cycle_diagram: items = [{"label": "Phase 1", "detail": "Short phrase"}, ...] (3-5 stages in a closed loop)
- timeline: items = [{"year": "0.1s", "label": "Event", "detail": "Short explanation"}, ...] (3-5 milestones; great for split-second chain reactions!)
- equation_steps: formula = "F = m * a", items = [{"label": "Symbol", "detail": "Meaning in plain words"}, ...] (3-4 breakdown rows)
- hierarchy_tree: items = [{"label": "Root", "detail": "Overview"}, {"label": "Branch A", "detail": "Role"}, {"label": "Branch B", "detail": "Role"}, {"label": "Branch C", "detail": "Role"}] (4-5 items; first item is root)
- key_points: items = [{"label": "Point title", "detail": "Concise 6-12 word insight"}, ...] (3-4 items)
- outro_card: items = [{"label": "Takeaway 1"}, {"label": "Takeaway 2"}, {"label": "Takeaway 3"}] (2-3 takeaways)

Rules:
- Start scene 1 with "title_card" and end the final scene with "outro_card".
- Never repeat the exact same middle figure kind back to back.
- Match spoken narration keywords directly to figure item labels so animated highlights land on the beat.
- Include 2-3 `short_candidates` (each referencing 2-3 consecutive middle scenes that tell a complete mini-story for a 25-45s vertical YouTube Short).
- Avoid fabricating fake survey statistics; label conceptual scales clearly as relative/illustrative.
- Never use em dashes or emojis anywhere.
"""


def _template_guidance(template: str) -> str:
    mapping = {
        "roblox_explainer": (
            "STYLE: Roblox-style blocky obby/sandbox Shorts explainer (original procedural blocky art, zero trademark claims). "
            "Open directly on action with a punchy curiosity hook matching real-world physics/science to a familiar obby moment. "
            "No 'hey guys' or channel intro. Use roblox_obby_jump, roblox_speed_ramp, roblox_physics_fail, and roblox_real_world_sim "
            "to show each real-world concept visually, ending with one sharp payoff takeaway under 50 seconds."
        ),
        "cutaway_explainer": (
            "STYLE: Curiosity Cutaway breakdown. Open with a vivid 'What actually happens when...' hook. "
            "Trace the chain reaction split-second by split-second using cutaway_camera_dive, cutaway_cross_section, "
            "cutaway_heart_pressure, cutaway_slowmo_fracture, and a memorable twist or takeaway ending."
        ),
        "anime_breakdown": (
            "STYLE: Anime Explained deep dive (original conceptual diagrams only, no copyrighted art). "
            "Break down how the ability, power system, or fight move works mechanically: "
            "energy loop (cycle_diagram), mechanics tree (hierarchy_tree), Anime vs Real Physics (versus_split), "
            "equation_steps, or power tradeoff bars (comparison_bar)."
        ),
        "science_of_fails": (
            "STYLE: Science of Stupid physics explainer. Open with the hilarious setup of why people expect a stunt "
            "to work. Then dissect the exact physics failure using force_diagram, trajectory_arc (expected vs actual), "
            "equation_steps (torque/momentum/friction), and versus_split (Wrong Move vs Smart Physics)."
        ),
        "explainer": "Use a balanced mix of flowchart, force_diagram or chart_line, comparison_bar, and cycle_diagram.",
    }
    return mapping.get(template, mapping["cutaway_explainer"])


def _extract_json(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if match:
            return json.loads(match.group(0))
        raise


def _sanitize_text(text: str) -> str:
    return text.replace("\u2014", ", ").replace("\u2013", "-").strip()


def _auto_short_candidates(title: str, scenes: list[SceneSpec]) -> list[ShortCandidate]:
    middle = [s for s in scenes if s.figure.kind not in ("title_card", "outro_card")]
    if len(middle) < 2:
        return []
    candidates: list[ShortCandidate] = []
    # Slice 1: first two core visual scenes (hook + first reveal)
    s1 = middle[:2]
    candidates.append(
        ShortCandidate(
            title=f"{s1[0].title}: {title}"[:62] + " #shorts",
            hook=s1[0].narration[:140],
            scene_ids=[s.id for s in s1],
        )
    )
    # Slice 2: climax / comparison scenes if long enough
    if len(middle) >= 4:
        s2 = middle[2:4]
        candidates.append(
            ShortCandidate(
                title=f"{s2[0].title} Explained #shorts"[:68],
                hook=s2[0].narration[:140],
                scene_ids=[s.id for s in s2],
            )
        )
    return candidates


def generate_storyboard(
    topic_title: str,
    notes: str = "",
    category: str = "General",
    template: str = "cutaway_explainer",
    target_seconds: int = 45,
    video_format: str = "9x16",
    api_key_override: str | None = None,
) -> Storyboard:
    # Shorts-only channel: clamp duration under 58s and tighten scene count for punchy retention
    target_seconds = min(58, max(20, int(target_seconds or 45)))
    video_format = "9x16"
    api_key = (api_key_override or settings.gemini_api_key or os.getenv("GEMINI_API_KEY", "")).strip()
    scene_count = max(4, min(6, round(target_seconds / 10)))
    word_budget = max(65, int(target_seconds * 2.25))

    if api_key:
        try:
            return _generate_with_gemini(
                api_key=api_key,
                topic_title=topic_title,
                notes=notes,
                category=category,
                template=template,
                target_seconds=target_seconds,
                scene_count=scene_count,
                word_budget=word_budget,
                video_format=video_format,
            )
        except Exception as exc:
            raise RuntimeError(f"Gemini script generation failed: {exc}") from exc

    return _generate_local_fallback(
        topic_title=topic_title,
        notes=notes,
        category=category,
        template=template,
        target_seconds=target_seconds,
        video_format=video_format,
    )


def _generate_with_gemini(
    api_key: str,
    topic_title: str,
    notes: str,
    category: str,
    template: str,
    target_seconds: int,
    scene_count: int,
    word_budget: int,
    video_format: str,
) -> Storyboard:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    aspect_note = (
        "vertical 9:16 YouTube Short (keep figure labels crisp and punchy)"
        if video_format == "9x16"
        else "widescreen 16:9 YouTube explainer designed so sections can also be sliced into 9:16 Shorts"
    )
    user_prompt = (
        f"Topic: {topic_title}\n"
        f"Category: {category}\n"
        f"Additional direction: {notes or 'Keep hooks sharp, explain visually with physics/mechanics figures, and deliver a memorable payoff.'}\n"
        f"Format: {aspect_note}\n"
        f"Creative template: {_template_guidance(template)}\n"
        f"Target duration: about {target_seconds} seconds (~{word_budget} total spoken words).\n"
        f"Number of scenes: {scene_count} (first=title_card, last=outro_card).\n"
        "Return strict JSON only."
    )

    response = client.models.generate_content(
        model=settings.gemini_model,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            temperature=0.7,
        ),
    )

    data = _extract_json(response.text or "")
    data["title"] = _sanitize_text(str(data.get("title", topic_title)))[:95]
    data["description"] = _sanitize_text(str(data.get("description", "")))
    data["hook"] = _sanitize_text(str(data.get("hook", "")))
    data["tags"] = [str(t).strip() for t in data.get("tags", []) if str(t).strip()][:12]

    scenes: list[SceneSpec] = []
    for idx, s in enumerate(data.get("scenes", []), start=1):
        fig_raw = s.get("figure") or {}
        fig = FigureSpec(
            kind=str(fig_raw.get("kind", "key_points")).strip(),
            heading=_sanitize_text(str(fig_raw.get("heading", s.get("title", "")))),
            subtitle=_sanitize_text(str(fig_raw.get("subtitle", ""))),
            formula=_sanitize_text(str(fig_raw.get("formula", ""))),
            x_label=_sanitize_text(str(fig_raw.get("x_label", ""))),
            y_label=_sanitize_text(str(fig_raw.get("y_label", ""))),
            caption_note=_sanitize_text(str(fig_raw.get("caption_note", ""))),
            items=list(fig_raw.get("items", [])),
        )
        scenes.append(
            SceneSpec(
                id=idx,
                title=_sanitize_text(str(s.get("title", f"Part {idx}"))),
                narration=_sanitize_text(str(s.get("narration", ""))),
                visual_cue=_sanitize_text(str(s.get("visual_cue", ""))),
                figure=fig,
            )
        )

    if not scenes:
        raise ValueError("Gemini returned zero scenes.")

    shorts: list[ShortCandidate] = []
    for sc in data.get("short_candidates", []) or []:
        ids = [int(x) for x in sc.get("scene_ids", []) if 1 <= int(x) <= len(scenes)]
        if ids:
            shorts.append(
                ShortCandidate(
                    title=_sanitize_text(str(sc.get("title", data["title"])))[:90],
                    hook=_sanitize_text(str(sc.get("hook", ""))),
                    scene_ids=ids,
                )
            )
    if not shorts:
        shorts = _auto_short_candidates(data["title"], scenes)

    return Storyboard(
        title=data["title"],
        description=data["description"],
        tags=data["tags"] or [category.lower(), "explainer", "science"],
        hook=data["hook"],
        scenes=scenes,
        short_candidates=shorts,
        source=f"gemini:{settings.gemini_model}",
    )


def _generate_local_fallback(
    topic_title: str,
    notes: str,
    category: str,
    template: str,
    target_seconds: int,
    video_format: str,
) -> Storyboard:
    clean_title = _sanitize_text(topic_title).strip()
    detail_hint = _sanitize_text(notes)[:120] if notes else ""

    if template == "roblox_explainer":
        is_q = clean_title.lower().startswith(("why ", "how ", "what ", "when ", "can "))
        hook_line = (
            f"{clean_title}? Right before you try it in an obby, real-world physics already decides if you survive. "
            "Watch the exact second gravity takes over."
            if is_q
            else f"Right before you try {clean_title} in an obby, real-world physics already decides if you survive. "
            "Watch the exact second gravity takes over."
        )
        scenes = [
            SceneSpec(
                id=1,
                title="The Obby Physics Hook",
                narration=hook_line,
                visual_cue="Blocky avatar sprinting across a studded spawn pad and leaping an obby gap with gravity arrow",
                figure=FigureSpec(
                    kind="roblox_obby_jump",
                    heading=clean_title,
                    subtitle=detail_hint or "Obby jump power vs real gravity pull",
                    items=[],
                    caption_note="Illustrative blocky sandbox physics",
                ),
            ),
            SceneSpec(
                id=2,
                title="Speed & Stopping Force",
                narration=(
                    "Now double your speed down a steep ramp. "
                    "Kinetic energy does not double, it explodes, so stopping at the wall hits four times harder."
                ),
                visual_cue="Speed-boosted blocky avatar racing down neon studded ramp into a checkpoint wall",
                figure=FigureSpec(
                    kind="roblox_speed_ramp",
                    heading="Why Higher Speed Hits Harder",
                    subtitle="Watch momentum climb fast on the ramp before impact",
                    items=[],
                    caption_note="Sandbox velocity simulation (studs/s)",
                ),
            ),
            SceneSpec(
                id=3,
                title="The Balance Edge Fail",
                narration=(
                    "Step one stud past the balance point, and your own weight turns into tipping torque. "
                    "That single shift sends the plank spinning straight into the hazard zone."
                ),
                visual_cue="Blocky avatar crossing pivot edge as Center of Mass turns red and plank tips into lava",
                figure=FigureSpec(
                    kind="roblox_physics_fail",
                    heading="Why One Step Tips Everything",
                    subtitle="Center of mass crosses the pivot and torque wins",
                    items=[],
                    caption_note="Conceptual tipping torque demo",
                ),
            ),
            SceneSpec(
                id=4,
                title="Real-World Chain Reaction",
                narration=(
                    "In real life, every bridge, car crash, and jump follows the exact same chain: "
                    "trigger, force buildup, tipping point, and final reaction."
                ),
                visual_cue="Blocky avatar pushing studded domino blocks triggering a four-step chain reaction",
                figure=FigureSpec(
                    kind="roblox_real_world_sim",
                    heading="How Real Physics Chains Together",
                    subtitle="One tiny push scales into a full reaction",
                    items=[
                        {"year": "1", "label": "Trigger"},
                        {"year": "2", "label": "Force"},
                        {"year": "3", "label": "Tip Point"},
                        {"year": "4", "label": "Payoff"},
                    ],
                    caption_note="Cutaway Lab sandbox sim",
                ),
            ),
            SceneSpec(
                id=5,
                title="The Takeaway",
                narration=(
                    "Spot the balance point early, and you beat the physics every time. "
                    "Which real-world concept should we test in the obby next?"
                ),
                visual_cue="Clean summary takeaways for the Short ending",
                figure=FigureSpec(
                    kind="outro_card",
                    heading="Obby Physics Rules",
                    subtitle="Same rules run the real world",
                    items=[
                        {"label": "Gravity pulls down the instant your feet leave the pad"},
                        {"label": "Double the speed means four times the impact energy"},
                        {"label": "Cross the balance edge and torque always wins"},
                    ],
                ),
            ),
        ]
    elif template == "science_of_fails":
        scenes = [
            SceneSpec(
                id=1,
                title="The Setup",
                narration=(
                    f"It looks completely harmless right until physics steps in. "
                    f"Today on {clean_title}, let us break down the exact forces that turn a bold idea into an instant fail."
                ),
                visual_cue="Opening title frame introducing the stunt physics breakdown",
                figure=FigureSpec(
                    kind="title_card",
                    heading=clean_title,
                    subtitle=detail_hint or "How momentum, torque, and gravity take over",
                    items=[
                        {"label": "Science of Fails", "detail": "Real physics breakdown"},
                        {"label": "Visual Storyboard", "detail": "Forces, arcs, and fixes"},
                    ],
                ),
            ),
            SceneSpec(
                id=2,
                title="Slow-Mo Swing Release",
                narration=(
                    "Watch in slow motion what happens when you jump off a moving swing. "
                    "Forward momentum carries your body straight along a launch arc while gravity pulls you sharply downward toward impact."
                ),
                visual_cue="Animated 24fps articulated figure swinging, releasing mid-air, rotating, and landing with shockwave",
                figure=FigureSpec(
                    kind="animated_swing_fail",
                    heading="Slow-Motion Replay: The Early Release",
                    subtitle="Watch momentum and gravity split your path in mid-air",
                    items=[],
                    caption_note="Physics replay simulation (illustrative slow motion)",
                ),
            ),
            SceneSpec(
                id=3,
                title="Why Your Body Tips Over",
                narration=(
                    "The split second your feet touch down, your center of mass races forward past your support base. "
                    "Once that red plumb line crosses your feet, torque takes over and tips you straight forward."
                ),
                visual_cue="Animated tipping figure showing COM crossing outside the support base",
                figure=FigureSpec(
                    kind="animated_tipping_fail",
                    heading="The Tipping Point: Center of Mass",
                    subtitle="Crossing the edge of your feet creates unstoppable rotational torque",
                    items=[],
                    caption_note="Notice the plumb line exiting the green support base",
                ),
            ),
            SceneSpec(
                id=4,
                title="The Momentum Equation",
                narration=(
                    "Here is why the impact hurts way more than expected. "
                    "Kinetic energy grows with velocity squared, so doubling your launch speed does not double the energy, it quadruples it."
                ),
                visual_cue="Kinetic energy equation breakdown",
                figure=FigureSpec(
                    kind="equation_steps",
                    heading="Why Speed Multiplies Impact",
                    subtitle="Small speed jumps produce huge landing energy",
                    formula="KE = 0.5 * m * v^2",
                    items=[
                        {"label": "m", "detail": "Your total body mass carrying forward"},
                        {"label": "v^2", "detail": "Speed squared means double speed equals 4x energy"},
                        {"label": "KE", "detail": "Energy your knees and ground must absorb fast"},
                    ],
                ),
            ),
            SceneSpec(
                id=5,
                title="Wrong Move vs Smart Fix",
                narration=(
                    "Compare the wrong move with smart physics. "
                    "Leaning back locks your legs and triggers a spin, while bending your knees lowers your center of mass and absorbs energy cleanly."
                ),
                visual_cue="Side-by-side versus card comparing wrong technique vs smart physics",
                figure=FigureSpec(
                    kind="versus_split",
                    heading="Wrong Move vs Smart Physics",
                    subtitle="How to stay upright using the exact same laws",
                    items=[
                        {
                            "label": "Wrong Move",
                            "role": "wrong",
                            "detail": "Lock knees straight on landing; Launch off balance above target; Fight momentum at peak",
                        },
                        {
                            "label": "Smart Physics",
                            "role": "right",
                            "detail": "Bend knees to spread impact time; Keep center of mass low and centered; Release at peak forward speed",
                        },
                    ],
                ),
            ),
            SceneSpec(
                id=6,
                title="Final Takeaway",
                narration=(
                    "Remember, physics never takes a joke personally. "
                    "Respect momentum, control your center of mass, and let your knees absorb the landing energy."
                ),
                visual_cue="Summary takeaways card",
                figure=FigureSpec(
                    kind="outro_card",
                    heading="Three Physics Rules to Remember",
                    subtitle="Master these before attempting any bold stunt",
                    items=[
                        {"label": "Lower your center of mass to resist tipping torque"},
                        {"label": "Speed squared means tiny extra speed hits much harder"},
                        {"label": "Bend knees to stretch stopping time and cut peak force"},
                    ],
                ),
            ),
        ]
        shorts = [
            ShortCandidate(title=f"Why This Fail Happens in Seconds #shorts", hook=scenes[1].narration[:120], scene_ids=[2, 3]),
            ShortCandidate(title=f"Wrong Move vs Smart Physics #shorts", hook=scenes[3].narration[:120], scene_ids=[4, 5]),
        ]
    elif template == "anime_breakdown":
        scenes = [
            SceneSpec(
                id=1,
                title="Opening Hook",
                narration=(
                    f"In anime, {clean_title} looks effortless on screen. "
                    "But when you map out its mechanics and real-world physics, something wild happens."
                ),
                visual_cue="Title frame introducing the anime concept breakdown",
                figure=FigureSpec(
                    kind="title_card",
                    heading=clean_title,
                    subtitle=detail_hint or "Breaking down anime mechanics with real science",
                    items=[
                        {"label": "Anime Explained", "detail": "Original visual diagram"},
                        {"label": "Real Physics", "detail": "Energy, speed, and limits"},
                    ],
                ),
            ),
            SceneSpec(
                id=2,
                title="Power System Flow",
                narration=(
                    "Every iconic anime move follows a clear trigger chain. "
                    "First comes the charge phase, then focus concentrates energy, release converts it into thrust, and recoil tests the user's body."
                ),
                visual_cue="Four-step flowchart tracing energy from charge to recoil",
                figure=FigureSpec(
                    kind="flowchart",
                    heading="How the Ability Fires Step by Step",
                    subtitle="Every power system trades stamina for explosive output",
                    items=[
                        {"label": "Charge", "detail": "Gather internal energy"},
                        {"label": "Focus", "detail": "Compress into tight vector"},
                        {"label": "Release", "detail": "Convert energy to motion"},
                        {"label": "Recoil", "detail": "Equal opposite pushback"},
                    ],
                ),
            ),
            SceneSpec(
                id=3,
                title="Anime vs Real Physics",
                narration=(
                    "Here is the massive gap between anime rules and real physics. "
                    "Anime skips shockwave drag and bone stress, while real physics hits back with instant acceleration forces and intense heat."
                ),
                visual_cue="Split comparison between anime logic and real physics limits",
                figure=FigureSpec(
                    kind="versus_split",
                    heading="Anime Rules vs Real Physics",
                    subtitle="What makes the move awesome vs what breaks in reality",
                    items=[
                        {
                            "label": "Anime Logic",
                            "role": "wrong",
                            "detail": "Instant stop with zero recoil; Shockwaves spare nearby walls; Infinite air control mid-jump",
                        },
                        {
                            "label": "Real Physics",
                            "role": "right",
                            "detail": "Massive G-force hits organs; Air drag heats the front edge; Equal pushback launches you back",
                        },
                    ],
                ),
            ),
            SceneSpec(
                id=4,
                title="The Force Equation",
                narration=(
                    "By Newton's second law, force equals mass times acceleration. "
                    "Going from zero to blinding speed in a fraction of a second multiplies the required push to rocket-launch levels."
                ),
                visual_cue="Force equation showing mass times acceleration",
                figure=FigureSpec(
                    kind="equation_steps",
                    heading="The Hidden Acceleration Cost",
                    subtitle="Why instantaneous moves require monstrous force",
                    formula="F = m * (dv / dt)",
                    items=[
                        {"label": "m", "detail": "Mass of the fighter and gear being accelerated"},
                        {"label": "dv", "detail": "Huge jump in speed during the dash"},
                        {"label": "dt", "detail": "Tiny split-second window sends force skyrocketing"},
                    ],
                ),
            ),
            SceneSpec(
                id=5,
                title="Stamina Feedback Loop",
                narration=(
                    "That is why the best power systems build a risk cycle: "
                    "draw energy, push past limits, pay the fatigue cost, and adapt technique for the next round."
                ),
                visual_cue="Cycle diagram of risk-reward power loop",
                figure=FigureSpec(
                    kind="cycle_diagram",
                    heading="The Risk-Reward Power Loop",
                    subtitle="Why smart anime writers add real physical limits",
                    items=[
                        {"label": "Charge", "detail": "Draw core energy"},
                        {"label": "Strike", "detail": "Peak burst output"},
                        {"label": "Drain", "detail": "Fatigue and recoil"},
                        {"label": "Adapt", "detail": "Refine next form"},
                    ],
                ),
            ),
            SceneSpec(
                id=6,
                title="Takeaways",
                narration=(
                    "Great anime feels grounded when rules have real tradeoffs. "
                    "Add a Gemini key in Settings anytime to generate custom breakdowns for your favorite series."
                ),
                visual_cue="Summary outro card",
                figure=FigureSpec(
                    kind="outro_card",
                    heading="Key Breakdown Takeaways",
                    subtitle="Why physics makes anime battles smarter",
                    items=[
                        {"label": "Power systems feel exciting when limits force creative tactics"},
                        {"label": "Shorter acceleration time multiplies peak G-force dramatically"},
                        {"label": "Connect Gemini in Settings for deep episode-specific scripts"},
                    ],
                ),
            ),
        ]
        shorts = [
            ShortCandidate(title=f"Anime Rules vs Real Physics #shorts", hook=scenes[2].narration[:120], scene_ids=[2, 3]),
            ShortCandidate(title=f"The Real Force Behind Anime Moves #shorts", hook=scenes[3].narration[:120], scene_ids=[4, 5]),
        ]
    else:
        # Default: Curiosity Cutaway style
        opener = (
            clean_title
            if clean_title.lower().startswith(("what ", "why ", "how "))
            else f"What Actually Happens: {clean_title}"
        )
        scenes = [
            SceneSpec(
                id=1,
                title="The Hook",
                narration=(
                    f"{opener}. Most people never picture the chain reaction happening behind the scenes. "
                    "Let us zoom right into the timeline from the very first second."
                ),
                visual_cue="High-impact curiosity opening frame",
                figure=FigureSpec(
                    kind="title_card",
                    heading=opener,
                    subtitle=detail_hint or "A split-second visual chain reaction explained",
                    items=[
                        {"label": "Curiosity Breakdown", "detail": "Fast visual timeline"},
                        {"label": "Physics & Mechanics", "detail": "Cause to payoff"},
                    ],
                ),
            ),
            SceneSpec(
                id=2,
                title="Macro to Micro Dive",
                narration=(
                    "Let us zoom straight inside what looks totally solid on the surface. "
                    "At ten times magnification the fiber matrix appears, and deep inside the core everything begins shifting under load."
                ),
                visual_cue="Cinematic 1x to 100x zoom dive with rushing micro particles and focus reticle",
                figure=FigureSpec(
                    kind="cutaway_camera_dive",
                    heading="Zooming Deep Inside the Structure",
                    subtitle="What really happens beneath the surface at 100x",
                    items=[],
                    caption_note="Stylized cutaway zoom simulation",
                ),
            ),
            SceneSpec(
                id=3,
                title="Cross-Section Compression",
                narration=(
                    "As downward pressure ramps up, the outer layer bends inward first while the cushion core absorbs energy and heats up. "
                    "The exact moment stress crosses its limit, microscopic cracks flash outward."
                ),
                visual_cue="3D-shaded layered cross-section compressing with bloom glow, cracks, and callouts",
                figure=FigureSpec(
                    kind="cutaway_cross_section",
                    heading="Inside the Compression Cutaway",
                    subtitle="Watch the load travel from outer shield straight to the core",
                    items=[],
                    caption_note="Cutaway Lab layered cross-section",
                ),
            ),
            SceneSpec(
                id=4,
                title="Pressure & Pulse Spike",
                narration=(
                    "Inside a closed chamber, stress does not rise gently. "
                    "Flow particles accelerate, pressure climbs past one hundred eighty percent, and every cycle hits faster and harder."
                ),
                visual_cue="Pulsing cutaway pressure chamber with accelerating flow and live rolling ECG strip",
                figure=FigureSpec(
                    kind="cutaway_heart_pressure",
                    heading="When Internal Pressure Spikes",
                    subtitle="Faster cycles multiply stress on surrounding walls",
                    items=[],
                    caption_note="Conceptual pressure & pulse simulation",
                ),
            ),
            SceneSpec(
                id=5,
                title="Slow-Mo Fracture & Snap",
                narration=(
                    "Finally, watch the structural core bend far past its comfort zone. "
                    "Heat concentrates dead center, a hairline crack splits the top edge, and one sudden snap releases every drop of stored energy."
                ),
                visual_cue="3D-lit beam bending with stress heatmap, crack warning, sudden snap break, and flying debris",
                figure=FigureSpec(
                    kind="cutaway_slowmo_fracture",
                    heading="The Exact Moment It Snaps",
                    subtitle="Heatmap stress peaks right at the bend before breaking",
                    items=[],
                    caption_note="Illustrative slow-motion fracture simulation",
                ),
            ),
            SceneSpec(
                id=6,
                title="The Payoff",
                narration=(
                    "And that is why tiny triggers can create dramatic reactions. "
                    "Spot the tipping point early, and the entire mystery clicks into place."
                ),
                visual_cue="Summary outro takeaways",
                figure=FigureSpec(
                    kind="outro_card",
                    heading="The Big Takeaway",
                    subtitle="Three visual lessons to keep in mind",
                    items=[
                        {"label": "Silent buildup stores energy long before anything looks wrong"},
                        {"label": "Competing forces flip rapidly once a tipping threshold breaks"},
                        {"label": "Seeing the timeline explains why reactions feel instant"},
                    ],
                ),
            ),
        ]
        shorts = [
            ShortCandidate(title=f"Zoom Into What Happens When It Snaps #shorts", hook=scenes[1].narration[:120], scene_ids=[2, 3]),
            ShortCandidate(title=f"Slow-Mo Fracture & Pressure Spike #shorts", hook=scenes[4].narration[:120], scene_ids=[4, 5]),
        ]

    # Keep local fallback storyboards punchy and strictly under 60s for YouTube Shorts
    if len(scenes) > 5:
        scenes = [scenes[0], scenes[1], scenes[2], scenes[4], scenes[-1]]
        for idx, s in enumerate(scenes, start=1):
            s.id = idx

    short_title = f"{clean_title}"[:86]
    if "#shorts" not in short_title.lower():
        short_title = f"{short_title} #shorts"

    description = (
        f"{short_title}\n\n"
        "Chapters:\n"
        + "\n".join(f"- {s.title}" for s in scenes)
        + "\n\nCreated by Cutaway Lab | #shorts #cutawaylab #physics #science"
    )
    tags = [t for t in [category.lower(), template.replace("_", " "), "shorts", "youtubeshorts", "cutaway lab", "physics", "science"] if t]
    return Storyboard(
        title=short_title[:95],
        description=description,
        tags=tags,
        hook=scenes[0].narration,
        scenes=scenes,
        short_candidates=[],
        source="local_template",
    )
