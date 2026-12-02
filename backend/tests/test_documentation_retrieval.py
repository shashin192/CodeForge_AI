
import unittest


def get_root_readme_presence(tree_response: dict) -> bool | None:
    """
    Determine root README presence.

    True  = README found.
    False = Complete tree confirms README is absent.
    None  = Tree is truncated; presence is unknown.
    """

    if tree_response.get("truncated", True):
        return None

    tree = tree_response.get("tree", [])

    root_readme_names = {
        "readme",
        "readme.md",
        "readme.mdx",
        "readme.rst",
        "readme.txt",
    }

    for item in tree:

        if item.get("type") != "blob":
            continue

        path = item.get("path", "")

        if (
            isinstance(path, str)
            and "/" not in path
            and path.lower() in root_readme_names
        ):
            return True

    return False


class TestDocumentationPathClassification(unittest.TestCase):

    def test_documentation_extensions(self):

        paths = [
            "README.md",
            "docs/architecture.md",
            "CONTRIBUTING.rst",
            "src/main.py",
        ]

        documentation = []

        for path in paths:

            filename = path.rsplit("/", 1)[-1].lower()

            extension = (
                "." + filename.rsplit(".", 1)[-1]
                if "." in filename
                else ""
            )

            if (
                filename.startswith("readme")
                or filename.startswith("contributing")
                or extension in {
                    ".md",
                    ".mdx",
                    ".rst",
                    ".adoc",
                }
                or path.lower().startswith("docs/")
            ):
                documentation.append(path)

        self.assertIn("README.md", documentation)
        self.assertIn("docs/architecture.md", documentation)
        self.assertIn("CONTRIBUTING.rst", documentation)
        self.assertNotIn("src/main.py", documentation)

    def test_root_readme_detection_is_not_nested_readme(self):

        tree_response = {
            "truncated": False,
            "tree": [
                {"path": "README.md", "type": "blob"},
                {"path": "docs/README.md", "type": "blob"},
            ],
        }

        self.assertTrue(
            get_root_readme_presence(tree_response)
        )

    def test_tree_truncation_is_not_treated_as_missing_readme(self):

        tree_response = {
            "truncated": True,
            "tree": [],
        }

        self.assertIsNone(
            get_root_readme_presence(tree_response)
        )

    def test_complete_tree_without_readme_confirms_absence(self):

        tree_response = {
            "truncated": False,
            "tree": [
                {"path": "src/main.py", "type": "blob"},
                {"path": "docs/README.md", "type": "blob"},
            ],
        }

        self.assertIs(
            get_root_readme_presence(tree_response),
            False,
        )


if __name__ == "__main__":
    unittest.main()
