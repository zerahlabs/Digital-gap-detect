from salon_gap.models import (
    Effort,
    Gap,
    Channel,
    Salon,
    Severity,
    HealthScore,
)


def test_hyperlocal_keywords_include_area_and_city():
    s = Salon(id="x", name="X", area="R.S. Puram", city="Coimbatore",
              services=["hair colour"])
    kws = s.hyperlocal_keywords
    assert "salon in R.S. Puram" in kws
    assert "salon in Coimbatore" in kws
    assert "salon near me" in kws
    assert "hair colour in Coimbatore" in kws
    # de-duplicated
    assert len(kws) == len({k.lower() for k in kws})


def test_gap_priority_and_serialisation():
    g = Gap(id="a.b", title="T", severity=Severity.CRITICAL, channel=Channel.SEO,
            description="d", recommendation="r", effort=Effort.LOW,
            score_impact=5.0)
    assert g.priority == 4.0  # 4.0 weight / 1.0 cost
    d = g.to_dict()
    assert d["severity"] == "critical"
    assert d["channel"] == "seo"
    assert d["priority"] == 4.0
    # medium effort lowers priority
    g.effort = Effort.MEDIUM
    assert g.priority == 2.0


def test_health_grades():
    assert HealthScore.grade_for(92) == "A"
    assert HealthScore.grade_for(85) == "B"
    assert HealthScore.grade_for(72) == "C"
    assert HealthScore.grade_for(63) == "D"
    assert HealthScore.grade_for(50) == "E"
    assert HealthScore.grade_for(20) == "F"
    assert HealthScore.band_for(85) == "Strong"
    assert HealthScore.band_for(20) == "Critical"


def test_salon_from_dict_ignores_unknown_keys():
    s = Salon.from_dict({"id": "a", "name": "N", "area": "A", "city": "C",
                         "bogus_field": 1})
    assert s.id == "a"
    assert not hasattr(s, "bogus_field")
