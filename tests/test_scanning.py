import pytest

from obsidian_powertool.scanning import names_a_file, scan, scan_body, split_front_matter


class TestFrontMatter:
    def test_front_matter_at_the_top_is_split_from_the_body(self):
        raw, body = split_front_matter("---\ntitle: x\n---\nBody\n")
        assert raw == "title: x"
        assert body == "Body\n"

    def test_dashes_later_in_the_note_are_not_front_matter(self):
        raw, body = split_front_matter("Intro\n---\ntitle: x\n---\n")
        assert raw is None
        assert body == "Intro\n---\ntitle: x\n---\n"

    def test_body_lines_count_from_the_top_of_the_note(self):
        note = scan("---\ntitle: x\n---\n## Heading\n")
        assert note.body_line == 4
        assert note.headings[0].span.line == 4


class TestCode:
    def test_nothing_inside_a_fenced_block_is_a_structure(self):
        note = scan("```\nx = arr[[0]]\nsee [[Target]] and ![[a.png]]\n# not a heading\n```\n")
        assert note.links == []
        assert note.embeds == []
        assert note.headings == []
        assert len(note.code) == 1

    def test_nothing_inside_inline_code_is_a_structure(self):
        note = scan("Use `[[Target]]` or ``a ` [[Other]]`` literally.\n")
        assert note.links == []
        assert len(note.code) == 2

    def test_inline_code_never_crosses_a_blank_line(self):
        note = scan("A stray ` backtick.\n\nA real [[Link]] and `code`.\n")
        assert [link.note for link in note.links] == ["Link"]

    def test_an_unclosed_fence_runs_to_the_end(self):
        note = scan("Before [[A]].\n```\nafter [[B]]\n")
        assert [link.note for link in note.links] == ["A"]

    def test_a_longer_fence_holds_shorter_ones(self):
        note = scan("````\n```\n[[Inside]]\n```\n````\n[[After]]\n")
        assert [link.note for link in note.links] == ["After"]
        assert len(note.code) == 1

    def test_a_fence_is_closed_only_by_its_own_character(self):
        note = scan("```\n~~~\n[[Inside]]\n```\n[[After]]\n")
        assert [link.note for link in note.links] == ["After"]

    def test_a_fence_that_names_a_language_closes_nothing(self):
        note = scan("```\n```python\n[[Inside]]\n```\n[[After]]\n")
        assert [link.note for link in note.links] == ["After"]

    def test_a_longer_fence_closes_a_shorter_one(self):
        note = scan("```\n[[Inside]]\n`````\n[[After]]\n")
        assert [link.note for link in note.links] == ["After"]

    def test_only_a_line_feed_ends_a_line(self):
        note = scan("```\ncode\u2028```\n[[Inside]]\n```\n# After\x0c# same line\n")
        assert note.links == []
        assert [(heading.text, heading.span.line) for heading in note.headings] == [("After\x0c# same line", 5)]

    def test_indented_lines_are_not_code(self):
        note = scan("1. Step\n    2. [[splay|splayujeme]] the node\n")
        assert [link.note for link in note.links] == ["splay"]


class TestComments:
    def test_inline_and_multiline_comments_are_found(self):
        note = scan_body("Keep %%hide%% this.\n%%\nmore\n%%\n")
        assert [(c.span.start, c.span.end) for c in note.comments] == [(5, 13), (20, 30)]

    def test_nothing_inside_a_comment_is_a_structure(self):
        note = scan_body("%%[[Gone]] ![[a.png]]\n## Hidden\n%%\n")
        assert note.links == [] and note.embeds == [] and note.headings == []

    def test_comment_marks_inside_code_are_not_a_comment(self):
        assert scan_body("`%%code%%`\n").comments == []

    def test_unclosed_comment_is_not_a_comment(self):
        assert scan_body("50%% done\n").comments == []


class TestHighlights:
    def test_highlight_gives_its_two_marks(self):
        assert [(m.span.start, m.span.end) for m in scan_body("a ==big deal== b").highlight_marks] == [(2, 4), (12, 14)]

    @pytest.mark.parametrize("text", ["x == y == z", "`==code==`", "%%==hidden==%%", "[[a==b==c]]", "==**bold**=="])
    def test_not_a_highlight(self, text):
        assert scan_body(text).highlight_marks == []


class TestNoteEmbeds:
    @pytest.mark.parametrize("text, note", [
        ("![[Other note]]", "Other note"),
        ("![[Other note#Usage|see]]", "Other note"),
        ("![[Version 2.0 notes]]", "Version 2.0 notes"),
    ])
    def test_note_embed_is_a_link(self, text, note):
        scanned = scan_body(text)
        assert [link.note for link in scanned.links] == [note] and scanned.embeds == []

    @pytest.mark.parametrize("text", ["![[a.png|200]]", "![[Scan.PDF]]"])
    def test_file_embed_stays_an_embed(self, text):
        assert scan_body(text).links == []


class TestBlockReferences:
    @pytest.mark.parametrize("text, display", [("[[note#^abc123]]", None), ("[[note#^abc123|see]]", "see")])
    def test_block_reference_names_only_its_note(self, text, display):
        [link] = scan_body(text).links
        assert (link.note, link.heading, link.display) == ("note", "", display)


class TestDataview:
    def test_dataview_fences_are_found_with_their_line(self):
        note = scan_body("Intro\n```dataview\nTABLE x\n```\n```dataviewjs\ndv.list()\n```\n```python\ncode\n```\n")
        assert [block.span.line for block in note.dataview_blocks] == [2, 5]

    def test_dataview_inside_a_comment_is_only_the_comment(self):
        note = scan_body("%%\n```dataview\nTABLE x\n```\n%%\n")
        assert note.dataview_blocks == [] and len(note.comments) == 1


class TestLinks:
    def test_link_parts_are_read_from_the_brackets(self):
        link = scan("[[logical contracts#Preconditions | precondition]]\n").links[0]
        assert (link.note, link.heading, link.display) == ("logical contracts", "Preconditions", "precondition")

    def test_same_note_and_nested_heading_links(self):
        same_note, nested = scan("[[#Example]] and [[note#H1#H2]]\n").links
        assert (same_note.note, same_note.heading) == ("", "Example")
        assert nested.heading == "H2"

    def test_link_without_display_text_has_none(self):
        assert scan("[[2PC]]\n").links[0].display is None


class TestEmbedsAndImages:
    def test_embed_size_and_alt_are_read(self):
        width_only, both, alt_and_size = scan("![[a.png|300]] ![[b.png|200x100]] ![[c.png|Caption|500]]\n").embeds
        assert (width_only.target, width_only.width, width_only.height) == ("a.png", "300", None)
        assert (both.width, both.height) == ("200", "100")
        assert (alt_and_size.alt, alt_and_size.width) == ("Caption", "500")

    def test_markdown_image_and_link_are_told_apart(self):
        note = scan("![Fig 1](a%20b.png) and [web](https://example.com)\n")
        assert [(image.alt, image.url) for image in note.markdown_images] == [("Fig 1", "a%20b.png")]
        assert [(link.text, link.url) for link in note.markdown_links] == [("web", "https://example.com")]

    def test_replaceable_structures_are_in_text_order(self):
        note = scan("![x](a.png) [[B]] ![[c.png]]\n")
        assert [structure.span.start for structure in note.replaceable] == [0, 12, 18]


class TestPositions:
    def test_line_and_column_are_counted_in_characters(self):
        link = scan_body("český text\nmore [[ABA problém]]\n").links[0]
        assert (link.span.line, link.span.column) == (2, 6)
        assert "český text\nmore [[ABA problém]]\n"[link.span.start:link.span.end] == "[[ABA problém]]"


class TestHeadings:
    def test_heading_level_and_text(self):
        heading = scan("### Linearizability (Atomická):\n").headings[0]
        assert (heading.level, heading.text) == (3, "Linearizability (Atomická):")

    def test_tag_is_not_a_heading(self):
        assert scan("#tag\n").headings == []


class TestTags:
    def test_a_tag_starts_a_line_or_follows_a_space(self):
        note = scan("#first word #second\n\t#third\n")
        assert [tag.name for tag in note.tags] == ["first", "second", "third"]

    def test_a_tag_holds_letters_digits_underscores_hyphens_and_slashes(self):
        note = scan("#čeština #y1984 #to-read #snake_case #area/topic\n")
        assert [tag.name for tag in note.tags] == ["čeština", "y1984", "to-read", "snake_case", "area/topic"]

    def test_a_tag_ends_at_the_first_character_it_cannot_hold(self):
        note = scan("See #bus, then #area/topic/.\n")
        assert [tag.name for tag in note.tags] == ["bus", "area/topic"]

    def test_digits_alone_are_not_a_tag(self):
        assert scan("Issue #1984 and #12/34 and #-\n").tags == []

    def test_digits_with_anything_else_are_a_tag(self):
        assert [tag.name for tag in scan("#1984_ #12-34 #y1984\n").tags] == ["1984_", "12-34", "y1984"]

    def test_an_empty_level_of_nesting_is_not_a_tag(self):
        assert scan("#a//b\n").tags == []

    def test_a_hash_inside_a_word_or_an_address_is_not_a_tag(self):
        assert scan("C#sharp, a#b and https://example.org/#top\n").tags == []

    def test_a_heading_is_not_a_tag_but_may_hold_one(self):
        note = scan("# Heading #inside\n##nospace\n")
        assert [tag.name for tag in note.tags] == ["inside"]

    def test_nothing_inside_code_a_comment_or_a_link_is_a_tag(self):
        note = scan("`#code` %% #hidden %% [[note| #shown]] [text](url #frag) ![[a.png| #alt]]\n```\n#fenced\n```\n")
        assert note.tags == []

    def test_a_tag_knows_where_it_is(self):
        tag = scan("---\ntitle: x\n---\nSee #bus.\n").tags[0]
        assert (tag.span.line, tag.span.column) == (4, 5)


class TestNamesAFile:
    @pytest.mark.parametrize("target", ["a.png", "paper.PDF", "folder/clip.mp4"])
    def test_a_target_ending_in_an_embedded_file_type_names_a_file(self, target):
        assert names_a_file(target)

    @pytest.mark.parametrize("target", ["Other note", "Version 2.0 notes", "notes/RAFT.md", "setup.py"])
    def test_any_other_target_names_a_note(self, target):
        assert not names_a_file(target)
