"""SQLAlchemy models. Every ISIC code is stored with its revision."""
from datetime import datetime
from sqlalchemy import (Column, DateTime, Float, ForeignKey, Integer, String,
                        Text, UniqueConstraint)
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class ReferenceSource(Base):
    __tablename__ = "reference_sources"
    id = Column(Integer, primary_key=True)
    revision = Column(String(10), nullable=False)
    kind = Column(String(30), nullable=False)  # structure | correspondence
    file_name = Column(String(255), nullable=False)
    stored_path = Column(String(500))
    source_url = Column(String(500))
    version_label = Column(String(50))
    sha256 = Column(String(64), nullable=False)
    rows_imported = Column(Integer, default=0)
    downloaded_on = Column(String(20))
    imported_at = Column(DateTime, default=datetime.utcnow)


class IsicCategory(Base):
    __tablename__ = "isic_categories"
    id = Column(Integer, primary_key=True)
    revision = Column(String(10), nullable=False, index=True)
    code = Column(String(10), nullable=False)
    title = Column(Text, nullable=False)
    level = Column(String(10), nullable=False)  # section|division|group|class
    parent_code = Column(String(10))
    section = Column(String(2))
    division = Column(String(2))
    source_id = Column(Integer, ForeignKey("reference_sources.id"))
    __table_args__ = (UniqueConstraint("revision", "code"),)


class ClassificationNote(Base):
    __tablename__ = "classification_notes"
    id = Column(Integer, primary_key=True)
    category_id = Column(Integer, ForeignKey("isic_categories.id"), nullable=False)
    note_type = Column(String(20), nullable=False)  # explanatory|includes|excludes
    text = Column(Text, nullable=False)


class Classification(Base):
    """A classification scheme (ISIC revision or national)."""
    __tablename__ = "classifications"
    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    version = Column(String(30), nullable=False)
    kind = Column(String(20), default="international")
    __table_args__ = (UniqueConstraint("name", "version"),)


class Correspondence(Base):
    __tablename__ = "correspondences"
    id = Column(Integer, primary_key=True)
    from_revision = Column(String(10), nullable=False)
    from_code = Column(String(10), nullable=False)
    to_revision = Column(String(10), nullable=False)
    to_code = Column(String(10), nullable=False)
    partial_flag = Column(String(10))
    from_code_with_section = Column(String(12))
    to_code_with_section = Column(String(12))
    from_title = Column(Text)
    to_title = Column(Text)
    change_type = Column(Text)
    change_description = Column(Text)
    source_id = Column(Integer, ForeignKey("reference_sources.id"))


class NationalCategory(Base):
    __tablename__ = "national_categories"
    id = Column(Integer, primary_key=True)
    classification_id = Column(Integer, ForeignKey("classifications.id"))
    code = Column(String(30), nullable=False)
    title = Column(Text, nullable=False)
    notes = Column(Text)
    level = Column(String(20))
    parent_code = Column(String(30))


class MappingResult(Base):
    __tablename__ = "mapping_results"
    id = Column(Integer, primary_key=True)
    classification_id = Column(Integer, ForeignKey("classifications.id"))
    national_code = Column(String(30), nullable=False)
    national_title = Column(Text)
    isic_revision = Column(String(10), nullable=False)
    isic_code = Column(String(10))
    mapping_type = Column(String(30))
    similarity_score = Column(Float)
    rationale = Column(Text)
    validation_status = Column(String(20), default="suggested")
    expert_comments = Column(Text)


class ClassificationJob(Base):
    __tablename__ = "classification_jobs"
    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    job_type = Column(String(20))  # individual|bulk|mapping
    isic_revision = Column(String(10))
    language = Column(String(5))
    parameters = Column(Text)  # JSON
    n_records = Column(Integer, default=0)
    status = Column(String(20), default="created")


class ClassificationResult(Base):
    __tablename__ = "classification_results"
    id = Column(Integer, primary_key=True)
    job_id = Column(Integer, ForeignKey("classification_jobs.id"))
    business_id = Column(String(100))
    original_description = Column(Text)
    normalized_description = Column(Text)
    isic_revision = Column(String(10))
    proposed_code = Column(String(10))
    candidate_rank = Column(Integer)
    similarity_score = Column(Float)
    confidence_level = Column(String(10))
    rationale = Column(Text)
    validation_status = Column(String(20), default="suggested")
    validated_code = Column(String(10))


class ValidationHistory(Base):
    __tablename__ = "validation_history"
    id = Column(Integer, primary_key=True)
    at = Column(DateTime, default=datetime.utcnow)
    object_type = Column(String(20))  # classification|mapping
    object_id = Column(Integer)
    action = Column(String(20))  # accept|modify|reject|not_selected
    old_value = Column(String(50))
    new_value = Column(String(50))
    expert = Column(String(100))
    comment = Column(Text)
