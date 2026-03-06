from sqlalchemy import CheckConstraint, UniqueConstraint

from models.comment import Comment, CommentVote


def test_comment_model_matches_planned_schema():
    table = Comment.__table__

    assert table.name == "comments"
    assert set(table.c.keys()) == {
        "id",
        "security_id",
        "user_id",
        "parent_comment_id",
        "body",
        "upvotes",
        "downvotes",
        "created_at",
        "updated_at",
    }

    assert table.c["parent_comment_id"].nullable is True
    assert table.c["body"].nullable is False
    assert next(iter(table.c["security_id"].foreign_keys)).ondelete == "CASCADE"
    assert next(iter(table.c["user_id"].foreign_keys)).ondelete == "CASCADE"
    assert next(iter(table.c["parent_comment_id"].foreign_keys)).ondelete == "CASCADE"

    check_names = {
        constraint.name
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }
    assert "ck_comments_body_length" in check_names
    assert "ck_comments_upvotes_nonnegative" in check_names
    assert "ck_comments_downvotes_nonnegative" in check_names

    index_names = {index.name for index in table.indexes}
    assert "ix_comments_security_created_at" in index_names
    assert "ix_comments_parent_created_at" in index_names
    assert "ix_comments_user_id" in index_names


def test_comment_vote_model_matches_planned_schema():
    table = CommentVote.__table__

    assert table.name == "comment_votes"
    assert set(table.c.keys()) == {
        "id",
        "comment_id",
        "user_id",
        "vote_value",
        "created_at",
    }

    assert next(iter(table.c["comment_id"].foreign_keys)).ondelete == "CASCADE"
    assert next(iter(table.c["user_id"].foreign_keys)).ondelete == "CASCADE"

    unique_names = {
        constraint.name
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    assert "uq_comment_votes_comment_user" in unique_names

    check_names = {
        constraint.name
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }
    assert "ck_comment_votes_value" in check_names

    index_names = {index.name for index in table.indexes}
    assert "ix_comment_votes_user_id" in index_names
