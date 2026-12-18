"""Original classroom examples and visual direction. Illustrate a method, never override the topic."""
from __future__ import annotations

from src.lms_agents.tools.assessment_plan import _AGE, _EVIDENCE
from src.lms_agents.tools.grade_levels import grade_label

_GRADES = (
    "Read directions aloud. Let students point or act before asking for a mark.",
    "Model one step with a familiar object. Pair a short spoken phrase with a picture.",
    "Use two short directions and a drawing or a sentence to explain a choice.",
    "Connect a worked example to a labeled representation, then vary one feature.",
    "Ask for a short reason using a precise term and one visible piece of evidence.",
    "Move from a model to independent application and a check in a different context.",
    "Connect two representations. Introduce new symbols alongside their meanings.",
    "Contrast two strategies and ask which assumption makes each work.",
    "Evaluate an unfamiliar claim from data and identify a possible limitation.",
    "Model the conventions of the course before asking for an independent explanation.",
    "Reconcile representations or sources with attention to their limitations.",
    "Require a justified decision under constraints and consider an alternative.",
    "Apply a method to an unfamiliar setting, defend the result and test its assumptions.",
)

# The four examples in each row progress from early elementary to secondary.
_METHODS = {
    "math": (
        "Connect objects, diagrams and notation. Identify units and the whole before calculating.",
        "Use a data-driven scale or manipulatives with exact counts, never a painted graph.",
        "Treating a larger denominator as a larger share.",
        "Recompute the result, verify units, scale, endpoints and equivalent forms.",
        ("Compose 7 from two groups of 3 and 4 counters.",
         "Shade 3 of 6 equal sections and compare with one half of an identical whole.",
         "Compare 6 pencils for $3 and 10 for $4 by price per pencil ($0.50 and $0.40).",
         "Graph y=(x²−4)/(x−2) with a hole at (2,4) and justify the excluded input.")),
    "ela": (
        "Model the target language feature in context and connect a claim to a specific detail.",
        "Use numbered lines or a sequence organizer. Keep the evidence in the reading.",
        "Treating an inference as an exact quotation.",
        "Check each quotation and location, accept other readings with evidence.",
        ("Say bat, ball and moon aloud. Ask which two start alike.",
         "Compare the verbs sprinted and walked in the same sentence to explain pace.",
         "Compare two narrators describing one event. Cite a phrase showing perspective.",
         "Evaluate a counterargument using an author's concession and the surrounding paragraph.")),
    "science": (
        "Elicit a prediction, examine observations and revise a model using evidence.",
        "Use a verified specimen photo or labeled diagram. Show the same scale for comparisons.",
        "Inferring a mechanism solely from an observed association.",
        "Check physical quantities, comparison conditions, labels and what the evidence supports.",
        ("Sort pictures of a seed and a sprout by what has visibly changed.",
         "Compare day and night temperatures on an identical scale and describe a pattern.",
         "Interpret two cooling curves with the same starting temperature and different insulation.",
         "Distinguish a heritable change in population frequency from an individual response.")),
    "social": (
        "Establish place, time and authorship before asking what the evidence supports.",
        "Provide a verified map with legend or dated, attributed source excerpts.",
        "Treating one participant's account as representative of everyone.",
        "Check dates, boundaries and source provenance. Label fictional reconstructions.",
        ("Use a classroom map to find the shelf east of the door.",
         "Compare a dated town photograph with a recent one and list one unchanged feature.",
         "Compare accounts of a local decision by two stakeholders with different interests.",
         "Use a census table and an editorial to test a claim about migration.")),
    "computing": (
        "Demonstrate state changes, make a prediction and debug a single failing input.",
        "Use a trace table with one row per transition and exact code indentation.",
        "Confusing the last index with the number of elements.",
        "Trace boundary cases by hand. Check outputs and accept equivalent algorithms.",
        ("Follow turn, step, step on a grid, then swap the first two commands.",
         "Start at 1 and repeat double three times. Record 2, 4 and 8.",
         "Trace a running sum over [3, 0, 2] and show why zero leaves the sum unchanged.",
         "Find the first loop boundary that skips the last element. Test an empty and a singleton list.")),
    "languages": (
        "Teach a meaningful exchange at the selected proficiency and change the communicative purpose.",
        "Pair an object or scene with the message. Keep listening scripts in teacher notes.",
        "Confusing a grammatically possible response with one that addresses the question.",
        "Check idiom, register, target-language agreement and plausible alternative phrasing.",
        ("Greet a partner, point to a familiar object and name it in the target language.",
         "Use a pictured menu to request one item, then respond to a change of choice.",
         "Arrange a meeting, change one detail and confirm the new time orally.",
         "Compare formal and informal requests to reschedule a visit and justify the register.")),
    "music": (
        "Establish the pulse, model a phrase and ask students to reproduce or alter one element.",
        "Use aligned beat cells or verified notation with a visible start cue and marked rests.",
        "Skipping the duration of a rest.",
        "Count the complete measure including silent beats. Check pitch range and cue clarity.",
        ("Echo two claps and two silent beats while keeping the pulse.",
         "Build four beats using two quarter notes and a half note.",
         "Compare two eighth notes with a quarter note at the same tempo.",
         "Write two contrasting endings in 3/4 with equal bar lengths and explain the cadence.")),
    "arts": (
        "Demonstrate a technique, compare choices and let the student revise deliberately.",
        "Use side-by-side samples with a single visual variable and a clear area to sketch.",
        "Assuming more detail always makes the focal point clearer.",
        "Score observable changes and their intended effect, never personal taste.",
        ("Repeat a curved line to create a soft texture, then try a jagged one.",
         "Make one shape stand out by changing only the surrounding value.",
         "Compare two crops of one composition, then redraw for a different focal point.",
         "Critique and revise a poster's negative space for readability at a distance.")),
    "drama": (
        "Keep a short script fixed, vary one performance choice and discuss its effect.",
        "Show a simple stage map with audience orientation, cues and movement paths.",
        "Confusing an actor's left with the audience's left.",
        "Check sightlines and cue order. Score observable choices and allow accessible staging.",
        ("Mirror a partner's gesture and freeze at the agreed signal.",
         "Perform the same greeting twice with different pauses and describe the effects.",
         "Change one entrance in a short scene to shift the audience's attention.",
         "Direct a status reversal through spacing and pauses while preserving the text.")),
    "pe": (
        "Model one observable skill, rehearse with a partner, then make a tactical choice.",
        "Use a top-down station map, directional arrows and seated or standing alternatives.",
        "Treating faster completion as evidence of better technique.",
        "Check available space, accessible alternatives and observable movement criteria.",
        ("Echo a two-part hand pattern with a partner from a chosen position.",
         "Choose a signal before passing a soft object to a ready partner.",
         "Choose between two passing lanes on a diagram and justify the open route.",
         "Adapt a small-sided game so every participant can receive and initiate a pass.")),
    "health": (
        "Evaluate a fictional situation and practice explaining a decision without personal disclosures.",
        "Use a short fictional message and a decision tree showing available options.",
        "Treating popularity as evidence of reliability.",
        "Separate observations from claims. Avoid diagnoses, private questions and unsupported advice.",
        ("Point to a trusted helper in a fictional playground situation.",
         "Identify what evidence is missing from a playground advertisement.",
         "Compare a student poll with an anonymous online claim and list their limits.",
         "Assess whether a voluntary survey can describe the whole school and propose a better sample.")),
    "business": (
        "Identify the customer's need and constraints, compare options and justify a decision.",
        "Use a readable invoice, budget table or labeled workflow with units and totals.",
        "Confusing sales revenue with profit.",
        "Recalculate totals, rates and rounding. Separate judgment from arithmetic.",
        ("Allocate five tokens between two classroom jobs without spending a token twice.",
         "Plan a class display with $12 when paper costs $5 and each marker costs $2.",
         "Compare two suppliers after including each delivery charge.",
         "Compare a $90 fixed cost and $6 unit margin with 14 orders. Explain the one-unit gap.")),
}


def design_for(grade, band, family):
    label = grade_label(grade)
    index = 0 if label == "K" else int(label) if label and label.isdigit() else -1
    guidance = {"development": _GRADES[index] if 0 <= index <= 12 else _AGE[band],
                "access": _AGE[band], "evidence": _EVIDENCE.get(family, _EVIDENCE["generalist"])}
    if family in _METHODS:
        method, visual, misconception, verification, examples = _METHODS[family]
        guidance.update(method=method, visual=visual, misconception=misconception, verification=verification,
                        example=examples[("k2", "g35", "g68", "g912").index(band)])
    return guidance
