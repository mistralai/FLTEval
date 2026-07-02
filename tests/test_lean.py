from flteval.harness.images import DEFAULT_IMAGE_REPOSITORY
from flteval.harness.lean import heredoc_redirect, image_for_instance, make_heredoc_delimiter


def test_heredoc_delimiter_avoids_content_lines():
    delimiter = make_heredoc_delimiter("FLTEVAL_HEREDOC_0\nbody")
    assert delimiter == "FLTEVAL_HEREDOC_1"


def test_heredoc_redirect_quotes_delimiter():
    rendered = heredoc_redirect("/tmp/x", "hello", "DELIM")
    assert "cat <<'DELIM' > /tmp/x" in rendered
    assert rendered.endswith("\nDELIM")


def test_image_for_instance_uses_explicit_image():
    image = image_for_instance(
        {
            "instance_id": "example__flt-0001",
            "image_name": "example/repo:tag",
        }
    )
    assert image == "example/repo:tag"


def test_image_for_instance_defaults_to_dockerhub_tag():
    image = image_for_instance({"instance_id": "example__flt-0001"})
    assert image == f"{DEFAULT_IMAGE_REPOSITORY}:example__flt-0001"
