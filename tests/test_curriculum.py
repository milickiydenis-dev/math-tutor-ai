import unittest

from pydantic import ValidationError

from backend.knowledge.graph import Curriculum, KnowledgeMap, SkillRecord, Mastery, load_map


class CurriculumTest(unittest.TestCase):
    def test_curriculum(self):
        view = load_map()
        graph = view.curriculum
        self.assertEqual({t.id for t in graph.tracks}, {"math", "analysis", "strategy", "spatial", "school"})
        self.assertEqual((len(graph.domains), len(graph.competencies)), (17, 79))
        self.assertEqual({d.id for d in graph.domains}, {c.domain for c in graph.competencies})
        self.assertEqual(view.profile, {})
        self.assertEqual(SkillRecord().state, Mastery.UNKNOWN)
        self.assertEqual(KnowledgeMap(curriculum=graph).curriculum, graph)
        with self.assertRaises(ValidationError):
            SkillRecord(state=Mastery.MASTERED)
        with self.assertRaises(ValidationError):
            KnowledgeMap(curriculum=graph, profile={"absent": SkillRecord()})
        with self.assertRaises(ValidationError):
            KnowledgeMap(curriculum=graph, school=view.school.model_copy(update={"grades":{"absent":[1,2]}}))
        tracks = {d.id: d.track for d in graph.domains}
        owners = {c.id: tracks[c.domain] for c in graph.competencies}
        cross = sum(owners[p] != owners[c.id] for c in graph.competencies for p in c.prerequisites)
        self.assertGreater(cross, 0)
        print(cross, "cross-track edges")
        print(len(graph.competencies), "competencies,", len(graph.domains), "domains,",
              sum(len(c.prerequisites) for c in graph.competencies), "edges")
        for message, change in [
            ("Duplicate ID", lambda rows: rows.append(rows[0])),
            ("missing prerequisites", lambda rows: rows[0].update(prerequisites=["absent"])),
            ("Field required", lambda rows: rows[0]["labels"].pop("de")),
            ("invalid strategies", lambda rows: rows[0].update(strategies=["absent", "verify"])),
            ("Unknown or empty domain", lambda rows: rows[0].update(domain="absent")),
            ("Cycle", lambda rows: rows[0].update(prerequisites=[rows[1]["id"]])),
        ]:
            with self.subTest(message=message):
                data = graph.model_dump()
                rows = data["competencies"]
                rows[1]["prerequisites"] = [rows[0]["id"]]
                change(rows)
                with self.assertRaisesRegex(ValidationError, message):
                    Curriculum.model_validate(data)

