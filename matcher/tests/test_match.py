import pytest
import math
from shapely.geometry import LineString
from app.h3_index import H3SegmentIndex, Segment
from app.match import GeometryMatcher


class TestGeometryMatcher:
    """Test geometry matching functionality."""
    
    @pytest.fixture
    def sample_segments(self):
        """Create sample segments for testing."""
        segments = [
            Segment(
                segment_id="TEST-001",
                graph_id="TEST",
                geometry=LineString([(0.0, 0.0), (0.01, 0.0)]),  # East-west line
                h3_cells=["8928308280fffff"],
                attrs={"direction": "east"},
            ),
            Segment(
                segment_id="TEST-002", 
                graph_id="TEST",
                geometry=LineString([(0.0, 0.0), (0.0, 0.01)]),  # North-south line
                h3_cells=["8928308280fffff"],
                attrs={"direction": "north"},
            ),
        ]
        return segments
    
    @pytest.fixture
    def index_with_segments(self, sample_segments):
        """Create H3 index with sample segments."""
        index = H3SegmentIndex(h3_level=9)
        
        for segment in sample_segments:
            index.segments[segment.segment_id] = segment
            for cell in segment.h3_cells:
                if cell not in index.h3_to_segments:
                    index.h3_to_segments[cell] = []
                index.h3_to_segments[cell].append(segment.segment_id)
        
        return index
    
    @pytest.fixture
    def matcher(self, index_with_segments):
        """Create geometry matcher with test index."""
        return GeometryMatcher(
            index=index_with_segments,
            distance_threshold=100.0,  # 100m threshold for tests
            heading_threshold=45.0,
        )
    
    def test_exact_match(self, matcher):
        """Test matching a point exactly on a segment."""
        # Point at the midpoint of TEST-001 (east-west line)
        result = matcher.match_position(
            lat=0.0,
            lon=0.005,  # Midpoint
            heading=90.0,  # East heading
        )
        
        assert result is not None
        assert result["segment_id"] == "TEST-001"
        assert result["confidence"] > 0.8
        assert abs(result["distance_m"]) < 10  # Should be very close
    
    def test_no_match_too_far(self, matcher):
        """Test that distant points don't match."""
        result = matcher.match_position(
            lat=0.1,  # Very far from segments
            lon=0.1,
        )
        
        assert result is None
    
    def test_heading_consistency(self, matcher):
        """Test that heading affects matching."""
        # Point near TEST-001 (east-west) with north heading
        result_wrong_heading = matcher.match_position(
            lat=0.0001,  # Slightly north of line
            lon=0.005,
            heading=0.0,  # North heading (wrong for east-west line)
        )
        
        # Point near TEST-001 with east heading
        result_correct_heading = matcher.match_position(
            lat=0.0001,
            lon=0.005,
            heading=90.0,  # East heading (correct)
        )
        
        # Correct heading should have higher confidence
        if result_wrong_heading and result_correct_heading:
            assert result_correct_heading["confidence"] > result_wrong_heading["confidence"]
    
    def test_distance_calculation(self, matcher):
        """Test distance calculation accuracy."""
        # Point 50m north of TEST-001
        lat_offset = 50 / 111000  # Rough conversion: 1 degree ≈ 111km
        
        result = matcher.match_position(
            lat=lat_offset,
            lon=0.005,
        )
        
        assert result is not None
        assert 40 < result["distance_m"] < 60  # Should be approximately 50m
    
    def test_confidence_calculation(self, matcher):
        """Test confidence score calculation."""
        # Close point should have high confidence
        close_result = matcher.match_position(lat=0.0001, lon=0.005)
        
        # Far point should have lower confidence
        far_result = matcher.match_position(lat=0.001, lon=0.005)
        
        if close_result and far_result:
            assert close_result["confidence"] > far_result["confidence"]
    
    def test_graph_id_filtering(self, matcher):
        """Test filtering by graph_id."""
        result_with_filter = matcher.match_position(
            lat=0.0,
            lon=0.005,
            graph_id="TEST",
        )
        
        result_wrong_graph = matcher.match_position(
            lat=0.0,
            lon=0.005,
            graph_id="WRONG",
        )
        
        assert result_with_filter is not None
        assert result_wrong_graph is None
    
    def test_offset_calculation(self, matcher):
        """Test offset calculation along segment."""
        # Point at start of segment
        start_result = matcher.match_position(lat=0.0, lon=0.0)
        
        # Point at end of segment  
        end_result = matcher.match_position(lat=0.0, lon=0.01)
        
        if start_result and end_result:
            assert start_result["offset_m"] < end_result["offset_m"]
            assert start_result["offset_m"] >= 0
    
    def test_normalize_heading_diff(self, matcher):
        """Test heading difference normalization."""
        # Test cases for heading difference normalization
        assert abs(matcher._normalize_heading_diff(10)) == 10
        assert abs(matcher._normalize_heading_diff(350)) == 10  # 350 -> -10
        assert abs(matcher._normalize_heading_diff(-350)) == 10  # -350 -> 10
        assert abs(matcher._normalize_heading_diff(180)) == 180
        assert abs(matcher._normalize_heading_diff(-180)) == 180


class TestH3SegmentIndex:
    """Test H3 spatial indexing."""
    
    def test_line_to_h3_cells(self):
        """Test conversion of line coordinates to H3 cells."""
        index = H3SegmentIndex(h3_level=9)
        
        # Simple line
        coords = [[0.0, 0.0], [0.01, 0.0]]
        cells = index._line_to_h3_cells(coords)
        
        assert len(cells) > 0
        assert all(isinstance(cell, str) for cell in cells)
    
    def test_find_candidate_segments(self):
        """Test finding candidate segments using H3."""
        index = H3SegmentIndex(h3_level=9)
        
        # Add a test segment
        segment = Segment(
            segment_id="TEST-001",
            graph_id="TEST",
            geometry=LineString([(0.0, 0.0), (0.01, 0.0)]),
            h3_cells=["8928308280fffff"],
            attrs={},
        )
        
        index.segments["TEST-001"] = segment
        index.h3_to_segments["8928308280fffff"] = ["TEST-001"]
        
        # Find candidates near the segment
        candidates = index.find_candidate_segments(0.005, 0.0)
        
        assert "TEST-001" in candidates
    
    def test_point_to_line_distance(self):
        """Test point-to-line distance calculation."""
        index = H3SegmentIndex(h3_level=9)
        
        segment = Segment(
            segment_id="TEST-001",
            graph_id="TEST", 
            geometry=LineString([(0.0, 0.0), (0.01, 0.0)]),
            h3_cells=[],
            attrs={},
        )
        
        # Point on the line
        distance, offset, direction = index.point_to_line_distance(0.0, 0.005, segment)
        
        assert distance < 10  # Should be very close
        assert 0 <= offset <= 1000  # Offset should be reasonable
        assert direction in ["up", "down"]