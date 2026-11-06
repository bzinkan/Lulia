"""DEMO: K-LS1-1 lesson rebuilt with Replicate Flux images in place of scene SVGs.
Output goes to Worksheets/_tools/demo/ (outside the library index)."""
from wsgen import img_tag
from sci_visuals import air_puff

GRADE = "K"
GRADE_LABEL = "K"
SUBJECT = "Science"
OUT_DIR = "_tools/demo"

def im(name, w=170):
    return img_tag(name, w)

W = [{
"code": "K-LS1-1",
"domain": "Life Science — Plants, Animals & Their Needs",
"title": "What Living Things Need",
"intro": "All living things have <b>needs</b>. Plants need <b>water, light, and air</b>. Animals (and YOU!) need <b>food, water, and air</b>. When living things get what they need, they grow!",
"intro_review": "Plants need water + light + air. Animals need food + water + air.",
"notes": "DEMO VERSION with AI-generated illustrations. Misconceptions: plants 'eat dirt'; pets only need food; people aren't animals.",
"items_lesson": [
 dict(q="Circle what a PLANT needs.", type="pchoice", opts=[(im('water_glass',130), "water"), (im('food_bowl',130), "dog food")], ans="water"),
 dict(q="Circle what else a plant needs.", type="pchoice", opts=[(im('sunrise_horizon',130), "light"), (im('fish_bowl',130), "a fish")], ans="light"),
 dict(q="Circle what a DOG needs every day.", img="dog_friendly", type="pchoice", opts=[(im('food_bowl',130), "food"), (im('umbrella_red',130), "an umbrella")], ans="food"),
 dict(q="Which plant got water and light?", type="pchoice", opts=[(im('plant_healthy_pot',150), "A"), (im('plant_wilted_pot',150), "B")], ans="A"),
 dict(q="What happened to plant B?", img="plant_wilted_pot", type="tchoice", opts=["it did not get what it needs", "it is just sleepy"], ans="It did not get what it needs (water/light) — it wilted."),
 dict(q="Do animals need water too?", img="dog_friendly", type="yesno", ans="Yes"),
 dict(q="Match the living thing to ONE thing it needs.", type="match",
      left=[(im('plant_healthy_pot',90), "plant"), (im('dog_friendly',90), "dog"), (im('fish_bowl',90), "fish")],
      right=[(None, "water to swim in + air"), (im('sunrise_horizon',90), "light"), (im('food_bowl',90), "food")],
      ans="plant → light · dog → food · fish → water + air"),
 dict(q="Can you see air? Can you still breathe it?", art=air_puff(), type="tchoice", opts=["yes, I breathe it", "air is not real"], ans="yes, I breathe it"),
 dict(q="YOU are a living thing! Circle everything YOU need.", type="pchoice",
      opts=[(im('food_bowl',110), "food"), (im('water_glass',110), "water"), (im('puddle_sunshine',110), "air + sunshine")], ans="all of them"),
 dict(q="Draw a happy plant getting everything it needs.", type="drawbox", h=120, ans="Plant + sun/light + water + (air). At least two needs shown."),
],
"items_review": [
 dict(q="(demo — see full version in elementary/K/Science)", type="yesno", ans="-"),
]*1 + [dict(q="demo filler %d" % i, type="yesno", ans="-") for i in range(8)],
"items_quiz": [dict(q="demo filler %d" % i, type="yesno", ans="-") for i in range(8)],
}]
TESTS = []
