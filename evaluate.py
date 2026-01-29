"""
Evaluation script to measure extraction accuracy against ground truth.
Compares output.json with ground_truth.json and reports metrics.
"""
import json
from pathlib import Path
from typing import Dict, List, Tuple
from dataclasses import dataclass
from collections import defaultdict


# File paths
OUTPUT_FILE = Path(__file__).parent / "output.json"
GROUND_TRUTH_FILE = Path(__file__).parent / "ground_truth.json"


@dataclass
class FieldMetrics:
    """Metrics for a single field."""
    correct: int = 0
    total: int = 0
    
    @property
    def accuracy(self) -> float:
        """Calculate accuracy percentage."""
        if self.total == 0:
            return 0.0
        return (self.correct / self.total) * 100


class EvaluationReport:
    """Comprehensive evaluation report."""
    
    EVALUATED_FIELDS = [
        "product_line",
        "origin_port_code",
        "origin_port_name",
        "destination_port_code",
        "destination_port_name",
        "incoterm",
        "cargo_weight_kg",
        "cargo_cbm",
        "is_dangerous"
    ]
    
    def __init__(self):
        self.field_metrics: Dict[str, FieldMetrics] = {
            field: FieldMetrics() for field in self.EVALUATED_FIELDS
        }
        self.per_email_accuracy: Dict[str, float] = {}
        self.errors: List[Dict] = []
    
    def compare_values(self, extracted: any, expected: any, field: str) -> bool:
        """
        Compare two values based on field type.
        
        Rules:
        - Strings: case-insensitive, whitespace trimmed
        - Floats: exact match after rounding to 2 decimals
        - Null: only equals null
        - Booleans: exact match
        """
        # Handle nulls
        if extracted is None and expected is None:
            return True
        if extracted is None or expected is None:
            return False
        
        # String comparison
        if isinstance(expected, str):
            if not isinstance(extracted, str):
                return False
            return extracted.strip().lower() == expected.strip().lower()
        
        # Float comparison - round to 2 decimals
        if isinstance(expected, float):
            try:
                extracted_float = float(extracted)
                return round(extracted_float, 2) == round(expected, 2)
            except (ValueError, TypeError):
                return False
        
        # Boolean comparison
        if isinstance(expected, bool):
            return extracted == expected
        
        # Default comparison
        return extracted == expected
    
    def evaluate_email(self, email_id: str, extracted: Dict, expected: Dict) -> Tuple[int, int]:
        """
        Evaluate a single email.
        
        Returns:
            (correct_fields, total_fields)
        """
        correct = 0
        total = 0
        
        for field in self.EVALUATED_FIELDS:
            total += 1
            
            extracted_value = extracted.get(field)
            expected_value = expected.get(field)
            
            if self.compare_values(extracted_value, expected_value, field):
                correct += 1
                self.field_metrics[field].correct += 1
            else:
                # Log error for analysis
                if extracted_value != expected_value:
                    self.errors.append({
                        "email_id": email_id,
                        "field": field,
                        "extracted": extracted_value,
                        "expected": expected_value
                    })
            
            self.field_metrics[field].total += 1
        
        accuracy = (correct / total * 100) if total > 0 else 0
        self.per_email_accuracy[email_id] = accuracy
        
        return correct, total
    
    def generate_report(self) -> str:
        """Generate formatted evaluation report."""
        output = []
        output.append("\n" + "="*80)
        output.append("EXTRACTION ACCURACY EVALUATION REPORT")
        output.append("="*80)
        
        # Field-level metrics
        output.append("\n📊 FIELD-LEVEL ACCURACY:\n")
        output.append(f"{'Field':<25} {'Correct':<10} {'Total':<10} {'Accuracy':<10}")
        output.append("-" * 55)
        
        total_correct = 0
        total_fields = 0
        
        for field in self.EVALUATED_FIELDS:
            metrics = self.field_metrics[field]
            total_correct += metrics.correct
            total_fields += metrics.total
            output.append(
                f"{field:<25} {metrics.correct:<10} {metrics.total:<10} "
                f"{metrics.accuracy:>6.1f}%"
            )
        
        # Overall accuracy
        overall_accuracy = (total_correct / total_fields * 100) if total_fields > 0 else 0
        output.append("-" * 55)
        output.append(
            f"{'OVERALL':<25} {total_correct:<10} {total_fields:<10} "
            f"{overall_accuracy:>6.1f}%"
        )
        
        # Email accuracy distribution
        output.append("\n📈 EMAIL-LEVEL ACCURACY DISTRIBUTION:\n")
        
        # Group emails by accuracy ranges
        ranges = {
            "100% (Perfect)": (100, 100),
            "90-99%": (90, 99),
            "80-89%": (80, 89),
            "70-79%": (70, 79),
            "60-69%": (60, 69),
            "<60%": (0, 59)
        }
        
        for range_label, (min_acc, max_acc) in ranges.items():
            count = sum(1 for acc in self.per_email_accuracy.values() 
                       if min_acc <= acc <= max_acc)
            if count > 0:
                output.append(f"  {range_label:<20} {count:>3} emails")
        
        # Min, max, average email accuracy
        if self.per_email_accuracy:
            min_email = min(self.per_email_accuracy, key=self.per_email_accuracy.get)
            max_email = max(self.per_email_accuracy, key=self.per_email_accuracy.get)
            avg_accuracy = sum(self.per_email_accuracy.values()) / len(self.per_email_accuracy)
            
            output.append(f"\n  Minimum: {self.per_email_accuracy[min_email]:.1f}% ({min_email})")
            output.append(f"  Maximum: {self.per_email_accuracy[max_email]:.1f}% ({max_email})")
            output.append(f"  Average: {avg_accuracy:.1f}%")
        
        # Top errors (most common mismatches)
        if self.errors:
            output.append("\n⚠️  TOP ERRORS (Most Common Mismatches):\n")
            
            error_summary = defaultdict(int)
            for error in self.errors:
                key = f"{error['field']} mismatch"
                error_summary[key] += 1
            
            sorted_errors = sorted(error_summary.items(), key=lambda x: x[1], reverse=True)
            for error_type, count in sorted_errors[:10]:
                output.append(f"  • {error_type}: {count} occurrences")
        
        # Performance rating
        output.append("\n✅ ACCURACY RATING:\n")
        if overall_accuracy >= 90:
            rating = "🌟 Exceptional (90%+)"
        elif overall_accuracy >= 80:
            rating = "⭐ Strong (80-89%)"
        elif overall_accuracy >= 70:
            rating = "👍 Acceptable (70-79%)"
        else:
            rating = "⚠️  Needs improvement (<70%)"
        
        output.append(f"  {rating}")
        
        output.append("\n" + "="*80 + "\n")
        
        return "\n".join(output)
    
    def save_detailed_report(self, filepath: Path):
        """Save detailed error report to file."""
        report = {
            "summary": {
                "overall_accuracy": sum(m.correct for m in self.field_metrics.values()) / 
                                  sum(m.total for m in self.field_metrics.values() or 1) * 100,
                "total_emails": len(self.per_email_accuracy),
                "perfect_emails": sum(1 for acc in self.per_email_accuracy.values() if acc == 100),
                "field_accuracies": {
                    field: {
                        "correct": metrics.correct,
                        "total": metrics.total,
                        "accuracy": metrics.accuracy
                    }
                    for field, metrics in self.field_metrics.items()
                }
            },
            "email_accuracies": self.per_email_accuracy,
            "errors": self.errors
        }
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2)


def evaluate():
    """Main evaluation function."""
    if not OUTPUT_FILE.exists():
        print(f"❌ Output file not found: {OUTPUT_FILE}")
        print("   Run 'python extract.py' first to generate output.json")
        return 1
    
    if not GROUND_TRUTH_FILE.exists():
        print(f"❌ Ground truth file not found: {GROUND_TRUTH_FILE}")
        return 1
    
    # Load files
    with open(OUTPUT_FILE, 'r', encoding='utf-8') as f:
        output_data = json.load(f)
    
    with open(GROUND_TRUTH_FILE, 'r', encoding='utf-8') as f:
        ground_truth_data = json.load(f)
    
    # Create lookup for ground truth by email ID
    ground_truth = {item['id']: item for item in ground_truth_data}
    
    # Evaluate each extracted email
    report = EvaluationReport()
    
    for extracted_item in output_data:
        email_id = extracted_item['id']
        
        if email_id not in ground_truth:
            print(f"⚠️  Warning: {email_id} not found in ground truth")
            continue
        
        expected_item = ground_truth[email_id]
        report.evaluate_email(email_id, extracted_item, expected_item)
    
    # Print report
    print(report.generate_report())
    
    # Save detailed report
    report_file = Path(__file__).parent / "evaluation_report.json"
    report.save_detailed_report(report_file)
    print(f"📄 Detailed report saved to: {report_file}\n")
    
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(evaluate())
