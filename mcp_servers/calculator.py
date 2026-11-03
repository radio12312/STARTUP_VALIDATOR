"""
Financial Calculator MCP Server

Provides financial calculation tools including NPV, IRR, unit economics,
and general financial modeling capabilities.
"""

import math
import numpy as np
import numpy_financial as npf
from typing import Any, Dict, List, Optional, Union
from dataclasses import dataclass

from .base import MCPServer


@dataclass
class CashFlow:
    period: int
    amount: float
    description: str = ""


class CalculatorServer(MCPServer):
    """MCP Server for financial calculations."""
    
    def __init__(self, host: str = "localhost", port: int = 8102):
        super().__init__(
            name="calculator",
            version="1.0.0",
            host=host,
            port=port,
            description="Financial calculator with NPV, IRR, unit economics, and modeling"
        )
    
    def setup_tools(self):
        """Register calculator tools."""
        
        @self.register_tool(
            name="calculate",
            description="Evaluate a mathematical expression safely",
            input_schema={
                "type": "object",
                "properties": {
                    "expression": {"type": "string", "description": "Mathematical expression to evaluate"}
                },
                "required": ["expression"]
            }
        )
        def calculate(expression: str) -> Dict[str, Any]:
            return self._calculate(expression)
        
        @self.register_tool(
            name="npv",
            description="Calculate Net Present Value of cash flows",
            input_schema={
                "type": "object",
                "properties": {
                    "cash_flows": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "List of cash flows (negative for outflows, positive for inflows)"
                    },
                    "rate": {"type": "number", "description": "Discount rate (e.g., 0.1 for 10%)"},
                    "initial_investment": {"type": "number", "default": 0, "description": "Initial investment at period 0"}
                },
                "required": ["cash_flows", "rate"]
            }
        )
        def npv(cash_flows: List[float], rate: float, initial_investment: float = 0) -> Dict[str, Any]:
            return self._npv(cash_flows, rate, initial_investment)
        
        @self.register_tool(
            name="irr",
            description="Calculate Internal Rate of Return",
            input_schema={
                "type": "object",
                "properties": {
                    "cash_flows": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "List of cash flows including initial investment (negative) at index 0"
                    },
                    "guess": {"type": "number", "default": 0.1, "description": "Initial guess for IRR"}
                },
                "required": ["cash_flows"]
            }
        )
        def irr(cash_flows: List[float], guess: float = 0.1) -> Dict[str, Any]:
            return self._irr(cash_flows, guess)
        
        @self.register_tool(
            name="unit_economics",
            description="Calculate unit economics for a business",
            input_schema={
                "type": "object",
                "properties": {
                    "revenue_per_unit": {"type": "number", "description": "Revenue per unit sold"},
                    "variable_cost_per_unit": {"type": "number", "description": "Variable cost per unit"},
                    "fixed_costs": {"type": "number", "description": "Total fixed costs per period"},
                    "units_sold": {"type": "number", "description": "Number of units sold per period"},
                    "cac": {"type": "number", "default": 0, "description": "Customer Acquisition Cost"},
                    "ltv": {"type": "number", "default": 0, "description": "Lifetime Value (optional, calculated if not provided)"},
                    "churn_rate": {"type": "number", "default": 0, "description": "Monthly churn rate (0-1)"}
                },
                "required": ["revenue_per_unit", "variable_cost_per_unit", "fixed_costs", "units_sold"]
            }
        )
        def unit_economics(
            revenue_per_unit: float,
            variable_cost_per_unit: float,
            fixed_costs: float,
            units_sold: float,
            cac: float = 0,
            ltv: float = 0,
            churn_rate: float = 0
        ) -> Dict[str, Any]:
            return self._unit_economics(
                revenue_per_unit, variable_cost_per_unit, fixed_costs,
                units_sold, cac, ltv, churn_rate
            )
        
        @self.register_tool(
            name="financial_model",
            description="Build a simple financial projection model",
            input_schema={
                "type": "object",
                "properties": {
                    "revenue": {"type": "number", "description": "Starting monthly revenue"},
                    "revenue_growth_rate": {"type": "number", "description": "Monthly revenue growth rate (e.g., 0.1 for 10%)"},
                    "gross_margin": {"type": "number", "description": "Gross margin (0-1)"},
                    "operating_expenses": {"type": "number", "description": "Monthly operating expenses"},
                    "opex_growth_rate": {"type": "number", "default": 0, "description": "Monthly OpEx growth rate"},
                    "months": {"type": "integer", "default": 12, "description": "Number of months to project"},
                    "tax_rate": {"type": "number", "default": 0.21, "description": "Tax rate (0-1)"}
                },
                "required": ["revenue", "revenue_growth_rate", "gross_margin", "operating_expenses"]
            }
        )
        def financial_model(
            revenue: float,
            revenue_growth_rate: float,
            gross_margin: float,
            operating_expenses: float,
            opex_growth_rate: float = 0,
            months: int = 12,
            tax_rate: float = 0.21
        ) -> Dict[str, Any]:
            return self._financial_model(
                revenue, revenue_growth_rate, gross_margin,
                operating_expenses, opex_growth_rate, months, tax_rate
            )
        
        @self.register_tool(
            name="breakeven",
            description="Calculate breakeven point",
            input_schema={
                "type": "object",
                "properties": {
                    "fixed_costs": {"type": "number", "description": "Total fixed costs"},
                    "price_per_unit": {"type": "number", "description": "Price per unit"},
                    "variable_cost_per_unit": {"type": "number", "description": "Variable cost per unit"}
                },
                "required": ["fixed_costs", "price_per_unit", "variable_cost_per_unit"]
            }
        )
        def breakeven(fixed_costs: float, price_per_unit: float, variable_cost_per_unit: float) -> Dict[str, Any]:
            return self._breakeven(fixed_costs, price_per_unit, variable_cost_per_unit)
        
        @self.register_tool(
            name="roi",
            description="Calculate Return on Investment",
            input_schema={
                "type": "object",
                "properties": {
                    "gain": {"type": "number", "description": "Gain from investment"},
                    "cost": {"type": "number", "description": "Cost of investment"}
                },
                "required": ["gain", "cost"]
            }
        )
        def roi(gain: float, cost: float) -> Dict[str, Any]:
            return self._roi(gain, cost)
        
        @self.register_tool(
            name="payback_period",
            description="Calculate payback period for an investment",
            input_schema={
                "type": "object",
                "properties": {
                    "initial_investment": {"type": "number", "description": "Initial investment amount"},
                    "cash_flows": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "Periodic cash inflows"
                    }
                },
                "required": ["initial_investment", "cash_flows"]
            }
        )
        def payback_period(initial_investment: float, cash_flows: List[float]) -> Dict[str, Any]:
            return self._payback_period(initial_investment, cash_flows)
    
    def setup_resources(self):
        """Register resources."""
        
        @self.register_resource(
            uri="calculator://formulas",
            name="Financial Formulas Reference",
            description="Reference for financial formulas used",
            mime_type="application/json"
        )
        def formulas() -> Dict[str, Any]:
            return {
                "npv": "NPV = Σ(CF_t / (1+r)^t) - Initial Investment",
                "irr": "IRR: rate where NPV = 0",
                "unit_economics": {
                    "contribution_margin": "Revenue per unit - Variable cost per unit",
                    "breakeven_units": "Fixed costs / Contribution margin",
                    "ltv": "Revenue per unit * Gross margin / Churn rate",
                    "cac_payback": "CAC / (Revenue per unit * Gross margin)"
                },
                "financial_model": "Revenue projection with growth, margin, and expense modeling"
            }
    
    def setup_prompts(self):
        """Register prompts."""
        
        @self.register_prompt(
            name="startup_financial_plan",
            description="Generate prompts for building a startup financial plan",
            arguments=[
                {"name": "business_type", "type": "string", "description": "Type of business (SaaS, marketplace, e-commerce, etc.)"},
                {"name": "stage", "type": "string", "enum": ["pre-seed", "seed", "series-a", "growth"], "default": "seed"}
            ]
        )
        def startup_financial_plan(business_type: str, stage: str = "seed") -> List[Dict[str, str]]:
            base_prompts = [
                f"Calculate unit economics for a {business_type} business",
                f"Project 12-month financial model for {stage} stage {business_type}",
                f"Calculate breakeven analysis for {business_type}",
                f"Estimate CAC and LTV for {business_type}"
            ]
            return [{"role": "user", "content": p} for p in base_prompts]
    
    # Core calculation methods
    def _calculate(self, expression: str) -> Dict[str, Any]:
        """Safely evaluate a mathematical expression."""
        # Only allow safe operations
        allowed_names = {
            k: v for k, v in math.__dict__.items() if not k.startswith("_")
        }
        allowed_names.update({
            "abs": abs, "round": round, "min": min, "max": max,
            "sum": sum, "pow": pow
        })
        
        try:
            # Compile to check for safety
            code = compile(expression, "<string>", "eval")
            for name in code.co_names:
                if name not in allowed_names:
                    raise ValueError(f"Disallowed name: {name}")
            
            result = eval(code, {"__builtins__": {}}, allowed_names)
            return {"expression": expression, "result": result}
        except Exception as e:
            raise ValueError(f"Calculation error: {str(e)}")
    
    def _npv(self, cash_flows: List[float], rate: float, initial_investment: float = 0) -> Dict[str, Any]:
        """Calculate Net Present Value."""
        try:
            # numpy_financial expects initial investment as first element (negative)
            all_flows = [-initial_investment] + cash_flows if initial_investment else cash_flows
            npv_value = float(npf.npv(rate, all_flows))
            
            # Also calculate manually for verification
            manual_npv = sum(cf / (1 + rate) ** (i + 1) for i, cf in enumerate(cash_flows)) - initial_investment
            
            return {
                "npv": npv_value,
                "manual_npv": manual_npv,
                "rate": rate,
                "initial_investment": initial_investment,
                "cash_flows": cash_flows,
                "total_cash_flow": sum(cash_flows)
            }
        except Exception as e:
            raise ValueError(f"NPV calculation failed: {str(e)}")
    
    def _irr(self, cash_flows: List[float], guess: float = 0.1) -> Dict[str, Any]:
        """Calculate Internal Rate of Return."""
        try:
            irr_value = float(npf.irr(cash_flows))
            
            # Verify by calculating NPV at IRR
            npv_at_irr = float(npf.npv(irr_value, cash_flows))
            
            return {
                "irr": irr_value,
                "irr_percent": irr_value * 100,
                "npv_at_irr": npv_at_irr,
                "cash_flows": cash_flows,
                "guess": guess
            }
        except Exception as e:
            raise ValueError(f"IRR calculation failed: {str(e)}")
    
    def _unit_economics(
        self,
        revenue_per_unit: float,
        variable_cost_per_unit: float,
        fixed_costs: float,
        units_sold: float,
        cac: float = 0,
        ltv: float = 0,
        churn_rate: float = 0
    ) -> Dict[str, Any]:
        """Calculate unit economics."""
        contribution_margin = revenue_per_unit - variable_cost_per_unit
        contribution_margin_ratio = contribution_margin / revenue_per_unit if revenue_per_unit else 0
        
        breakeven_units = fixed_costs / contribution_margin if contribution_margin > 0 else float('inf')
        breakeven_revenue = breakeven_units * revenue_per_unit
        
        gross_profit = contribution_margin * units_sold
        net_profit = gross_profit - fixed_costs
        
        # Calculate LTV if not provided
        if ltv == 0 and churn_rate > 0:
            ltv = (revenue_per_unit * contribution_margin_ratio) / churn_rate
        elif ltv == 0:
            ltv = revenue_per_unit * contribution_margin_ratio * 12  # Assume 12-month lifetime
        
        # CAC payback period
        cac_payback_months = cac / (revenue_per_unit * contribution_margin_ratio) if cac > 0 and contribution_margin_ratio > 0 else 0
        
        # LTV:CAC ratio
        ltv_cac_ratio = ltv / cac if cac > 0 else 0
        
        return {
            "unit_economics": {
                "revenue_per_unit": revenue_per_unit,
                "variable_cost_per_unit": variable_cost_per_unit,
                "contribution_margin": contribution_margin,
                "contribution_margin_ratio": contribution_margin_ratio,
                "fixed_costs": fixed_costs,
                "units_sold": units_sold,
                "gross_profit": gross_profit,
                "net_profit": net_profit,
                "profit_margin": net_profit / (revenue_per_unit * units_sold) if units_sold > 0 else 0
            },
            "breakeven": {
                "units": breakeven_units,
                "revenue": breakeven_revenue
            },
            "customer_metrics": {
                "cac": cac,
                "ltv": ltv,
                "ltv_cac_ratio": ltv_cac_ratio,
                "cac_payback_months": cac_payback_months,
                "churn_rate": churn_rate
            }
        }
    
    def _financial_model(
        self,
        revenue: float,
        revenue_growth_rate: float,
        gross_margin: float,
        operating_expenses: float,
        opex_growth_rate: float = 0,
        months: int = 12,
        tax_rate: float = 0.21
    ) -> Dict[str, Any]:
        """Build financial projection model."""
        projections = []
        cumulative_revenue = 0
        cumulative_profit = 0
        
        for month in range(1, months + 1):
            month_revenue = revenue * (1 + revenue_growth_rate) ** (month - 1)
            month_opex = operating_expenses * (1 + opex_growth_rate) ** (month - 1)
            
            gross_profit = month_revenue * gross_margin
            ebitda = gross_profit - month_opex
            tax = max(0, ebitda * tax_rate)
            net_income = ebitda - tax
            
            cumulative_revenue += month_revenue
            cumulative_profit += net_income
            
            projections.append({
                "month": month,
                "revenue": round(month_revenue, 2),
                "gross_profit": round(gross_profit, 2),
                "operating_expenses": round(month_opex, 2),
                "ebitda": round(ebitda, 2),
                "tax": round(tax, 2),
                "net_income": round(net_income, 2),
                "cumulative_revenue": round(cumulative_revenue, 2),
                "cumulative_profit": round(cumulative_profit, 2)
            })
        
        return {
            "projections": projections,
            "summary": {
                "total_revenue": round(cumulative_revenue, 2),
                "total_profit": round(cumulative_profit, 2),
                "final_month_revenue": round(projections[-1]["revenue"], 2),
                "final_month_profit": round(projections[-1]["net_income"], 2),
                "profitable_months": sum(1 for p in projections if p["net_income"] > 0)
            },
            "assumptions": {
                "starting_revenue": revenue,
                "revenue_growth_rate": revenue_growth_rate,
                "gross_margin": gross_margin,
                "starting_opex": operating_expenses,
                "opex_growth_rate": opex_growth_rate,
                "months": months,
                "tax_rate": tax_rate
            }
        }
    
    def _breakeven(self, fixed_costs: float, price_per_unit: float, variable_cost_per_unit: float) -> Dict[str, Any]:
        """Calculate breakeven point."""
        contribution_margin = price_per_unit - variable_cost_per_unit
        
        if contribution_margin <= 0:
            return {
                "breakeven_units": float('inf'),
                "breakeven_revenue": float('inf'),
                "error": "Variable cost per unit must be less than price per unit"
            }
        
        breakeven_units = fixed_costs / contribution_margin
        breakeven_revenue = breakeven_units * price_per_unit
        
        return {
            "breakeven_units": round(breakeven_units, 2),
            "breakeven_revenue": round(breakeven_revenue, 2),
            "contribution_margin": round(contribution_margin, 2),
            "contribution_margin_ratio": round(contribution_margin / price_per_unit, 4),
            "fixed_costs": fixed_costs,
            "price_per_unit": price_per_unit,
            "variable_cost_per_unit": variable_cost_per_unit
        }
    
    def _roi(self, gain: float, cost: float) -> Dict[str, Any]:
        """Calculate Return on Investment."""
        if cost == 0:
            raise ValueError("Cost cannot be zero")
        
        roi_value = (gain - cost) / cost
        return {
            "roi": roi_value,
            "roi_percent": roi_value * 100,
            "gain": gain,
            "cost": cost,
            "net_profit": gain - cost
        }
    
    def _payback_period(self, initial_investment: float, cash_flows: List[float]) -> Dict[str, Any]:
        """Calculate payback period."""
        cumulative = 0
        payback_month = None
        
        for i, cf in enumerate(cash_flows):
            cumulative += cf
            if cumulative >= initial_investment and payback_month is None:
                # Linear interpolation for partial month
                prev_cumulative = cumulative - cf
                if cf > 0:
                    fraction = (initial_investment - prev_cumulative) / cf
                    payback_month = i + fraction
                else:
                    payback_month = i + 1
        
        return {
            "payback_period_months": round(payback_month, 2) if payback_month else None,
            "payback_achieved": payback_month is not None,
            "initial_investment": initial_investment,
            "total_cash_flows": sum(cash_flows),
            "cumulative_by_period": [
                sum(cash_flows[:i+1]) for i in range(len(cash_flows))
            ]
        }


# Module-level app for uvicorn module:app startup
calculator_server = CalculatorServer()
app = calculator_server.app