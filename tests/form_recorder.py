"""Local Forms draft reconstructed from successful writes for readback tests."""
from copy import deepcopy


class Draft:
    def __init__(self, form_id, info):
        self.form = {"formId": form_id, "info": deepcopy(info), "items": []}

    def apply(self, requests):
        for change in deepcopy(requests):
            if "updateSettings" in change:
                self.form["settings"] = change["updateSettings"]["settings"]
            elif "updateFormInfo" in change:
                self.form["info"].update(change["updateFormInfo"]["info"])
            elif "createItem" in change:
                add = change["createItem"]
                self.form["items"].insert(add["location"]["index"], add["item"])
            else:
                update = change["updateItem"]
                original = self.form["items"][update["location"]["index"]]
                source = update["item"]
                image = source["questionItem"]["image"]
                assert image.pop("sourceUri").startswith("https://")
                image["contentUri"] = "https://images.example.test/hosted"
                original["questionItem"]["image"] = image
                if "description" in source:
                    original["description"] = source["description"]

    def get(self):
        stored = deepcopy(self.form)
        for index, item in enumerate(stored["items"]):
            item["itemId"] = str(index)
            if "questionItem" in item:
                question = item["questionItem"]["question"]
                question["questionId"] = str(index)
                if not question.get("required"):
                    question.pop("required", None)
                if question.get("textQuestion") == {"paragraph": False}:
                    question["textQuestion"] = {}
        return stored
