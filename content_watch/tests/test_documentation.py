from django.test import TestCase


class DocumentationTests(TestCase):
    def test_home_page_opens_swagger(self):
        response = self.client.get("/", follow=True)

        self.assertContains(response, "Content Watch API")

    def test_schema_describes_parameters(self):
        schema = self.client.get(
            "/api/schema/", headers={"Accept": "application/json"}
        ).json()

        parameters = schema["paths"]["/api/watched/"]["get"]["parameters"]
        self.assertEqual(
            {parameter["name"] for parameter in parameters},
            {"changed", "user_id", "page"},
        )
        self.assertIn("/api/contents/{id}/changes/", schema["paths"])
