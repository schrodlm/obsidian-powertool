"""The tasks a note holds: its list items that start with a pair of brackets, open or not."""

from obsidian_powertool.query.tasks import tasks_in, tasks_of


def texts(content: str) -> list[tuple[str, str]]:
    return [(task.status, task.text) for task in tasks_of(content)]


class TestTasksOf:
    def test_list_items_with_brackets_are_tasks_in_the_order_written(self):
        assert texts("- [ ] Order the belt\n* [x] Print the bracket\n1. [ ] Tension it\n") == [
            (" ", "Order the belt"), ("x", "Print the bracket"), (" ", "Tension it"),
        ]

    def test_every_list_marker_opens_a_task(self):
        assert [text for _, text in texts("- [ ] a\n* [ ] b\n+ [ ] c\n1. [ ] d\n2) [ ] e\n")] == ["a", "b", "c", "d", "e"]

    def test_a_task_is_open_only_with_a_space_between_the_brackets(self):
        tasks = tasks_of("- [ ] a\n- [x] b\n- [X] c\n- [/] d\n- [-] e\n")
        assert [task.is_open for task in tasks] == [True, False, False, False, False]

    def test_an_indented_task_is_a_task(self):
        assert texts("- [ ] outer\n    - [ ] inner\n") == [(" ", "outer"), (" ", "inner")]

    def test_a_task_in_a_quote_or_a_callout_is_a_task(self):
        assert texts("> - [ ] quoted\n\n> [!todo] Plan\n> - [ ] in a callout\n>> - [x] deeper\n") == [
            (" ", "quoted"), (" ", "in a callout"), ("x", "deeper"),
        ]

    def test_a_list_item_without_brackets_is_no_task(self):
        assert texts("- plain\n- [] none\n") == []

    def test_brackets_without_text_or_outside_a_list_are_no_task(self):
        assert texts("- [ ]\n- [ ] \n[ ] no list\n- [ ]glued\n") == []

    def test_a_task_written_inside_code_is_none(self):
        assert texts("```\n- [ ] in a fence\n```\n- [ ] real\n") == [(" ", "real")]

    def test_a_task_written_inside_a_comment_is_none(self):
        assert texts("%%\n- [ ] hidden\n%%\n- [ ] real\n") == [(" ", "real")]

    def test_the_id_that_marks_a_task_as_a_block_is_not_its_text(self):
        assert texts("- [ ] Read the paper ^paper\n") == [(" ", "Read the paper")]

    def test_a_task_knows_its_line_counted_with_the_front_matter(self):
        assert [task.line for task in tasks_of("---\ntags: [a]\n---\nText\n- [ ] one\n\n- [ ] two\n")] == [5, 7]

    def test_only_a_line_feed_counts_as_the_end_of_a_line(self):
        tasks = tasks_of("one\x0cstill one\u2028same\r\n- [ ] first\r\n- [ ] second\r\n")
        assert [(task.line, task.text) for task in tasks] == [(2, "first"), (3, "second")]

    def test_a_task_knows_the_heading_it_stands_under(self):
        tasks = tasks_of("- [ ] above\n# Plan\n- [ ] first\n## [[Printer|The printer]]\n- [ ] second\n- [ ] third\n")
        assert [task.heading for task in tasks] == [None, "Plan", "The printer", "The printer"]


class TestTasksIn:
    def test_the_tasks_of_the_notes_come_note_by_note_with_their_note(self, read_vault):
        vault = read_vault({"a.md": "- [ ] one\n- [x] two\n", "b.md": "- [/] three\n"})
        found = tasks_in(vault, vault.notes, only_open=False)
        assert [(entry.note.name, entry.task.text) for entry in found] == [("a", "one"), ("a", "two"), ("b", "three")]

    def test_only_the_open_tasks_are_kept_when_asked(self, read_vault):
        vault = read_vault({"a.md": "- [ ] one\n- [x] two\n", "b.md": "- [/] three\n"})
        assert [entry.task.text for entry in tasks_in(vault, vault.notes, only_open=True)] == ["one"]
