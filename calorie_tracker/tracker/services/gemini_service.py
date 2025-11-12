import requests
from django.conf import settings
import json
import re


class GeminiNutritionService:
    """Service for analyzing food using Google Gemini AI"""
    
    def __init__(self):
        self.api_key = settings.GEMINI_API_KEY
        # Use v1beta API with gemini-2.5-flash (stable version)
        self.api_url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={self.api_key}"
    
    def analyze_food(self, food_description, serving_size=None):
        """
        Analyze food description and return nutritional breakdown
        
        Args:
            food_description: Natural language description (e.g., "chicken tikka masala with rice")
            serving_size: Optional serving size (e.g., "1 plate", "250g")
        
        Returns:
            dict with ingredients and nutrition data
        """
        
        # Construct the prompt
        prompt = self._build_prompt(food_description, serving_size)
        
        try:
            # Prepare the request payload
            payload = {
                "contents": [{
                    "parts": [{
                        "text": prompt
                    }]
                }]
            }
            
            # Make the API request
            response = requests.post(self.api_url, json=payload, timeout=30)
            response.raise_for_status()
            
            # Extract the text from the response
            response_data = response.json()
            if 'candidates' in response_data and len(response_data['candidates']) > 0:
                text_response = response_data['candidates'][0]['content']['parts'][0]['text']
                
                # Parse the response
                result = self._parse_response(text_response)
                
                return {
                    'success': True,
                    'data': result,
                    'raw_description': food_description
                }
            else:
                raise ValueError("No response from Gemini API")
            
        except Exception as e:
            return {
                'success': False,
                'error': str(e),
                'raw_description': food_description
            }
    
    def _build_prompt(self, food_description, serving_size):
        """Build the prompt for Gemini"""
        
        base_prompt = f"""
You are a nutrition expert. Analyze the following food item and provide a detailed breakdown.

Food: {food_description}
{f"Serving Size: {serving_size}" if serving_size else "Serving Size: Standard/typical serving"}

Please provide a JSON response with the following structure:
{{
  "meal_name": "Name of the dish/meal",
  "category": "Category (e.g., Indian Curry, Italian Pasta, American Fast Food, etc.)",
  "estimated_serving_size": "Estimated serving size in grams or common measurement",
  "estimated_serving_grams": "Numeric value in grams",
  "ingredients": [
    {{
      "name": "Ingredient name",
      "quantity": "Amount used",
      "calories": numeric_value,
      "protein": numeric_value,
      "carbohydrates": numeric_value,
      "fat": numeric_value,
      "fiber": numeric_value
    }}
  ],
  "total_nutrition": {{
    "calories": total_calories,
    "protein": total_protein_grams,
    "carbohydrates": total_carbs_grams,
    "fat": total_fat_grams,
    "fiber": total_fiber_grams,
    "sugar": estimated_sugar_grams,
    "sodium": estimated_sodium_mg
  }},
  "preparation_notes": "Brief description of typical preparation method",
  "dietary_tags": ["vegetarian/vegan/gluten-free/dairy-free/etc if applicable"],
  "confidence_level": "high/medium/low - based on how common/well-known the food is"
}}

Important guidelines:
1. Be as accurate as possible based on typical recipes and portions
2. If it's a common dish, use standard nutritional data
3. If it's a combination of foods (e.g., "chicken and rice"), break down each component
4. For restaurant or fast food items, account for typical cooking methods (oil, butter, etc.)
5. Provide realistic estimates - don't just guess
6. If uncertain about exact values, indicate in confidence_level

Return ONLY the JSON object, no additional text.
"""
        return base_prompt
    
    def _parse_response(self, response_text):
        """Parse Gemini's response into structured data"""
        
        # Extract JSON from response (sometimes Gemini adds extra text)
        json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
        
        if json_match:
            json_str = json_match.group(0)
            data = json.loads(json_str)
            
            # Validate and clean the data
            return self._validate_nutrition_data(data)
        else:
            raise ValueError("Could not parse JSON from Gemini response")
    
    def _validate_nutrition_data(self, data):
        """Validate and ensure all required fields are present"""
        
        # Ensure all required fields exist
        required_fields = {
            'meal_name': 'Unknown Food',
            'category': 'Other',
            'estimated_serving_size': '1 serving',
            'estimated_serving_grams': 100,
            'ingredients': [],
            'total_nutrition': {
                'calories': 0,
                'protein': 0,
                'carbohydrates': 0,
                'fat': 0,
                'fiber': 0,
                'sugar': 0,
                'sodium': 0
            },
            'preparation_notes': '',
            'dietary_tags': [],
            'confidence_level': 'medium'
        }
        
        # Fill in missing fields with defaults
        for key, default in required_fields.items():
            if key not in data:
                data[key] = default
        
        # Ensure nutrition values are numeric
        for key in data['total_nutrition']:
            try:
                data['total_nutrition'][key] = float(data['total_nutrition'][key])
            except (ValueError, TypeError):
                data['total_nutrition'][key] = 0.0
        
        return data
    
    def analyze_batch(self, food_descriptions):
        """Analyze multiple food items at once"""
        results = []
        
        for description in food_descriptions:
            result = self.analyze_food(description)
            results.append(result)
        
        return results
    
    def get_ingredient_alternatives(self, ingredient_name):
        """Get healthier alternatives for an ingredient"""
        
        prompt = f"""
Suggest 3-5 healthier alternatives for this ingredient: {ingredient_name}

For each alternative, explain:
1. Why it's healthier
2. How it affects the taste
3. Approximate calorie difference

Return as JSON array:
[
  {{
    "alternative": "Name",
    "health_benefit": "Why it's better",
    "taste_impact": "How taste changes",
    "calorie_difference": "Numeric difference in calories"
  }}
]
"""
        
        try:
            payload = {
                "contents": [{
                    "parts": [{
                        "text": prompt
                    }]
                }]
            }
            
            response = requests.post(self.api_url, json=payload, timeout=30)
            response.raise_for_status()
            
            response_data = response.json()
            if 'candidates' in response_data and len(response_data['candidates']) > 0:
                text_response = response_data['candidates'][0]['content']['parts'][0]['text']
                json_match = re.search(r'\[.*\]', text_response, re.DOTALL)
                
                if json_match:
                    return json.loads(json_match.group(0))
            return []
            
        except Exception as e:
            return []


# tracker/services/__init__.py
from .gemini_service import GeminiNutritionService

__all__ = ['GeminiNutritionService']