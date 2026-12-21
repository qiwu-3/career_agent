from app.domain.skills import parse_skill_list
from app.infrastructure.course_repository import (
    ExcelCourseRepository,
)
from app.infrastructure.curriculum_registry import CURRICULA


def main():
    for config in CURRICULA.values():
        repository = ExcelCourseRepository(
            file_path=config.path,
            major=config.major,
            plan_version=config.version,
        )

        courses = repository.list_courses()

        python_courses = [
            course
            for course in courses
            if "python" in parse_skill_list(course.skills)
        ]

        print(
            f"\n{config.major} / {config.version}"
            f"：{len(courses)}门课程"
        )

        print(f"映射说明：{config.mapping_note}")

        for course in python_courses:
            nature = (
                "必修"
                if course.is_required
                else "选修"
            )

            print(
                f"- {course.name}："
                f"{course.credits}学分，{nature}"
            )

            print(
                f"  Excel：{course.source}，"
                f"{course.sheet}，第{course.row}行"
            )

            if course.pdf_page is not None:
                print(
                    f"  培养方案PDF：第{course.pdf_page}页"
                )


if __name__ == "__main__":
    main()