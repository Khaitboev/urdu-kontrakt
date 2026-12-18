from kontrakt.roles import Profile, can_view_faculty, can_view_student

S = {"jshshir": "5", "tutor_jshshir": "3", "faculty_id": 1}


def p(role, j="x", fid=None):
    return Profile(1, j, "", role, "", fid, "")


def test_can_view_student():
    assert can_view_student(None, True, S)
    assert not can_view_student(None, False, S)
    assert can_view_student(p("tutor", "3"), False, S)
    assert not can_view_student(p("tutor", "9"), False, S)
    assert can_view_student(p("dean", fid=1), False, S)
    assert not can_view_student(p("accountant", fid=2), False, S)
    assert can_view_student(p("auditor"), False, S)
    assert can_view_student(p("student", "5"), False, S)
    assert not can_view_student(p("student", "6"), False, S)


def test_can_view_faculty():
    assert can_view_faculty(None, True, 1)
    assert can_view_faculty(p("prorector"), False, 1)
    assert can_view_faculty(p("dekan", fid=1), False, 1)
    assert not can_view_faculty(p("dekan", fid=2), False, 1)
    assert not can_view_faculty(p("tutor", fid=1), False, 1)
    assert not can_view_faculty(None, False, 1)
