class RecommendationService:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(RecommendationService, cls).__new__(cls)
        return cls._instance

    def generate_recommendations(self, tomorrow_kwh, summary, historical_averages):
        """
        Generates energy insight status (HIGH, NORMAL, LOW), baseline explanation,
        energy-saving suggestion, and weekly summary insight.
        """
        average_30 = historical_averages.get('average_30', 850.0)

        if tomorrow_kwh > average_30 * 1.15:
            status = "HIGH"
            message = (
                f"Tomorrow's predicted consumption ({tomorrow_kwh:.2f} kWh) is more than 15% above "
                f"the 30-day historical baseline ({average_30:.2f} kWh)."
            )
            suggested_action = (
                "Schedule high-load equipment outside peak hours, review HVAC temperature setpoints, "
                "and turn off non-essential lighting and lab systems after hours."
            )
        elif tomorrow_kwh < average_30 * 0.85:
            status = "LOW"
            message = (
                f"Tomorrow's predicted consumption ({tomorrow_kwh:.2f} kWh) is more than 15% below "
                f"the 30-day historical baseline ({average_30:.2f} kWh)."
            )
            suggested_action = (
                "Maintain standard energy-saving schedules and use low-demand windows for routine maintenance."
            )
        else:
            status = "NORMAL"
            message = (
                f"Tomorrow's predicted consumption ({tomorrow_kwh:.2f} kWh) is within the normal range "
                f"of the 30-day historical baseline ({average_30:.2f} kWh)."
            )
            suggested_action = (
                "Continue regular campus energy management practices and monitor daily readings for unusual spikes."
            )

        peak_day = summary.get('peak_day', 'N/A')
        peak_val = summary.get('peak_value', 0.0)
        lowest_day = summary.get('lowest_day', 'N/A')
        lowest_val = summary.get('lowest_value', 0.0)
        weekly_total = summary.get('weekly_total', 0.0)

        weekly_insight = (
            f"Projected 7-day total is {weekly_total:.2f} kWh. "
            f"Highest demand is expected on {peak_day} ({peak_val:.2f} kWh) and lowest on {lowest_day} ({lowest_val:.2f} kWh)."
        )

        return {
            "status": status,
            "message": message,
            "suggested_action": suggested_action,
            "weekly_insight": weekly_insight,
            "baseline_30d_avg": average_30
        }


# Singleton export
recommendation_service = RecommendationService()
