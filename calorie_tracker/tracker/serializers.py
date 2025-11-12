from rest_framework import serializers
from .models import (
    User, Food, FoodEntry, Exercise, ExerciseLog, 
    WeightLog, NutritionTip, WeeklySummary
)


class UserSerializer(serializers.ModelSerializer):
    bmr = serializers.SerializerMethodField()
    tdee = serializers.SerializerMethodField()
    calculated_calorie_goal = serializers.SerializerMethodField()
    
    class Meta:
        model = User
        fields = [
            'id', 'username', 'email', 'first_name', 'last_name',
            'age', 'gender', 'height', 'current_weight',
            'activity_level', 'weight_goal', 'target_weight', 'weekly_goal',
            'daily_calorie_goal', 'daily_protein_goal', 'daily_carbs_goal', 'daily_fat_goal',
            'bmr', 'tdee', 'calculated_calorie_goal'
        ]
        extra_kwargs = {'password': {'write_only': True}}
    
    def get_bmr(self, obj):
        return obj.calculate_bmr()
    
    def get_tdee(self, obj):
        return obj.calculate_tdee()
    
    def get_calculated_calorie_goal(self, obj):
        return obj.calculate_calorie_goal()


class FoodSerializer(serializers.ModelSerializer):
    """Complete food serializer with all nutritional information"""
    class Meta:
        model = Food
        fields = '__all__'


class FoodSearchSerializer(serializers.ModelSerializer):
    """Simplified serializer for search results"""
    class Meta:
        model = Food
        fields = ['id', 'name', 'brand', 'category', 'calories', 'protein', 
                  'carbohydrates', 'fat', 'serving_size', 'is_common']


class FoodEntrySerializer(serializers.ModelSerializer):
    """Serializer for food entries - what user ate"""
    food = FoodSerializer(read_only=True)
    food_id = serializers.IntegerField(write_only=True)
    total_calories = serializers.SerializerMethodField()
    nutrition = serializers.SerializerMethodField()
    
    class Meta:
        model = FoodEntry
        fields = [
            'id', 'user', 'food', 'food_id', 'servings', 'meal_type',
            'consumed_at', 'notes', 'total_calories', 'nutrition',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['user', 'created_at', 'updated_at']
    
    def get_total_calories(self, obj):
        return round(obj.total_calories(), 2)
    
    def get_nutrition(self, obj):
        return obj.nutritional_breakdown()


class FoodEntryCreateSerializer(serializers.ModelSerializer):
    """Simplified serializer for creating food entries"""
    class Meta:
        model = FoodEntry
        fields = ['food_id', 'servings', 'meal_type', 'consumed_at', 'notes']
    
    food_id = serializers.IntegerField()


class ExerciseSerializer(serializers.ModelSerializer):
    """Exercise database serializer"""
    class Meta:
        model = Exercise
        fields = '__all__'


class ExerciseLogSerializer(serializers.ModelSerializer):
    """Exercise log serializer with exercise details"""
    exercise = ExerciseSerializer(read_only=True)
    exercise_id = serializers.IntegerField(write_only=True)
    
    class Meta:
        model = ExerciseLog
        fields = [
            'id', 'user', 'exercise', 'exercise_id', 'duration',
            'calories_burned', 'performed_at', 'notes', 'created_at'
        ]
        read_only_fields = ['user', 'calories_burned', 'created_at']


class WeightLogSerializer(serializers.ModelSerializer):
    """Weight tracking serializer"""
    class Meta:
        model = WeightLog
        fields = ['id', 'user', 'weight', 'recorded_at', 'notes', 'created_at']
        read_only_fields = ['user', 'created_at']


class NutritionTipSerializer(serializers.ModelSerializer):
    """Nutrition tips with related foods"""
    food_items = FoodSearchSerializer(many=True, read_only=True)
    
    class Meta:
        model = NutritionTip
        fields = ['id', 'title', 'content', 'category', 'food_items', 'priority']


class WeeklySummarySerializer(serializers.ModelSerializer):
    """Weekly summary statistics"""
    class Meta:
        model = WeeklySummary
        fields = [
            'id', 'user', 'week_start', 'week_end',
            'total_calories_consumed', 'total_calories_burned', 'net_calories',
            'average_daily_calories', 'starting_weight', 'ending_weight',
            'weight_change', 'total_exercise_minutes', 'days_logged',
            'created_at'
        ]
        read_only_fields = ['user', 'created_at']


class DailySummarySerializer(serializers.Serializer):
    """Serializer for daily calorie/nutrition summary"""
    date = serializers.DateField()
    entries_count = serializers.IntegerField()
    total_calories_consumed = serializers.DecimalField(max_digits=8, decimal_places=2)
    total_calories_burned = serializers.IntegerField()
    net_calories = serializers.DecimalField(max_digits=8, decimal_places=2)
    calorie_goal = serializers.IntegerField()
    calories_remaining = serializers.DecimalField(max_digits=8, decimal_places=2)
    protein = serializers.DecimalField(max_digits=6, decimal_places=2)
    carbohydrates = serializers.DecimalField(max_digits=6, decimal_places=2)
    fat = serializers.DecimalField(max_digits=6, decimal_places=2)
    fiber = serializers.DecimalField(max_digits=6, decimal_places=2)
    sugar = serializers.DecimalField(max_digits=6, decimal_places=2)
    meal_breakdown = serializers.DictField()