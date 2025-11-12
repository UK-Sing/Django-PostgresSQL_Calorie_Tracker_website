from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils import timezone
from django.core.validators import MinValueValidator, MaxValueValidator
from decimal import Decimal


class User(AbstractUser):
    """Extended user model with health metrics for calorie calculations"""
    
    GENDER_CHOICES = [
        ('M', 'Male'),
        ('F', 'Female'),
        ('O', 'Other'),
    ]
    
    ACTIVITY_CHOICES = [
        ('sedentary', 'Sedentary (little or no exercise)'),
        ('light', 'Light (exercise 1-3 days/week)'),
        ('moderate', 'Moderate (exercise 3-5 days/week)'),
        ('active', 'Active (exercise 6-7 days/week)'),
        ('very_active', 'Very Active (intense exercise daily)'),
    ]
    
    GOAL_CHOICES = [
        ('lose', 'Lose Weight'),
        ('maintain', 'Maintain Weight'),
        ('gain', 'Gain Weight'),
    ]
    
    # Personal Info
    age = models.IntegerField(null=True, blank=True, validators=[MinValueValidator(10), MaxValueValidator(120)])
    gender = models.CharField(max_length=1, choices=GENDER_CHOICES, null=True)
    height = models.DecimalField(max_digits=5, decimal_places=2, null=True, help_text="Height in cm")
    current_weight = models.DecimalField(max_digits=5, decimal_places=2, null=True, help_text="Weight in kg")
    
    # Activity & Goals
    activity_level = models.CharField(max_length=20, choices=ACTIVITY_CHOICES, default='sedentary')
    weight_goal = models.CharField(max_length=10, choices=GOAL_CHOICES, default='maintain')
    target_weight = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="Target weight in kg")
    weekly_goal = models.DecimalField(max_digits=3, decimal_places=1, default=0.5, help_text="Weight change goal per week in kg")
    
    # Calculated Goals
    daily_calorie_goal = models.IntegerField(default=2000)
    daily_protein_goal = models.IntegerField(default=150, help_text="in grams")
    daily_carbs_goal = models.IntegerField(default=250, help_text="in grams")
    daily_fat_goal = models.IntegerField(default=65, help_text="in grams")
    
    def calculate_bmr(self):
        """Calculate Basal Metabolic Rate using Mifflin-St Jeor Equation"""
        if not all([self.current_weight, self.height, self.age, self.gender]):
            return None
        
        weight = float(self.current_weight)
        height = float(self.height)
        age = self.age
        
        if self.gender == 'M':
            return (10 * weight) + (6.25 * height) - (5 * age) + 5
        else:
            return (10 * weight) + (6.25 * height) - (5 * age) - 161
    
    def calculate_tdee(self):
        """Calculate Total Daily Energy Expenditure"""
        bmr = self.calculate_bmr()
        if not bmr:
            return None
        
        multipliers = {
            'sedentary': 1.2,
            'light': 1.375,
            'moderate': 1.55,
            'active': 1.725,
            'very_active': 1.9,
        }
        return bmr * multipliers.get(self.activity_level, 1.2)
    
    def calculate_calorie_goal(self):
        """Calculate daily calorie goal based on weight goal"""
        tdee = self.calculate_tdee()
        if not tdee:
            return 2000
        
        # 1 kg weight change = ~7700 calories
        weekly_calorie_change = float(self.weekly_goal) * 7700
        daily_adjustment = weekly_calorie_change / 7
        
        if self.weight_goal == 'lose':
            return int(tdee - abs(daily_adjustment))
        elif self.weight_goal == 'gain':
            return int(tdee + abs(daily_adjustment))
        else:  # maintain
            return int(tdee)


class Food(models.Model):
    """Food items with comprehensive nutritional information"""
    
    name = models.CharField(max_length=200, db_index=True)
    brand = models.CharField(max_length=200, blank=True)
    category = models.CharField(max_length=100, blank=True, help_text="e.g., Vegetables, Grains, Protein")
    serving_size = models.CharField(max_length=100, help_text="e.g., '100g', '1 cup', '1 piece'")
    serving_size_grams = models.DecimalField(max_digits=8, decimal_places=2, null=True)
    
    # Nutritional info per serving
    calories = models.IntegerField()
    protein = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    carbohydrates = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    fat = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    fiber = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    sugar = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    sodium = models.DecimalField(max_digits=8, decimal_places=2, default=0, help_text="in mg")
    
    # Additional micronutrients (optional)
    cholesterol = models.DecimalField(max_digits=6, decimal_places=2, default=0, help_text="in mg")
    vitamin_a = models.DecimalField(max_digits=6, decimal_places=2, default=0, help_text="in mcg")
    vitamin_c = models.DecimalField(max_digits=6, decimal_places=2, default=0, help_text="in mg")
    calcium = models.DecimalField(max_digits=6, decimal_places=2, default=0, help_text="in mg")
    iron = models.DecimalField(max_digits=6, decimal_places=2, default=0, help_text="in mg")
    
    # Metadata
    barcode = models.CharField(max_length=50, blank=True, null=True, db_index=True)
    is_verified = models.BooleanField(default=False, help_text="Verified by admin")
    is_common = models.BooleanField(default=False, help_text="Common/popular food item")
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='created_foods')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['name']
        indexes = [
            models.Index(fields=['name', 'brand']),
            models.Index(fields=['category']),
            models.Index(fields=['is_common']),
        ]
    
    def __str__(self):
        return f"{self.name} ({self.brand})" if self.brand else self.name


class FoodEntry(models.Model):
    """User's food consumption log - what they ate and when"""
    
    MEAL_TYPE_CHOICES = [
        ('breakfast', 'Breakfast'),
        ('lunch', 'Lunch'),
        ('dinner', 'Dinner'),
        ('snack', 'Snack'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='food_entries')
    food = models.ForeignKey(Food, on_delete=models.CASCADE, related_name='entries')
    servings = models.DecimalField(max_digits=6, decimal_places=2, default=1, help_text="Number of servings consumed")
    meal_type = models.CharField(max_length=20, choices=MEAL_TYPE_CHOICES)
    consumed_at = models.DateTimeField(default=timezone.now, db_index=True)
    notes = models.TextField(blank=True, help_text="Optional notes about the food")
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-consumed_at']
        verbose_name_plural = 'Food entries'
        indexes = [
            models.Index(fields=['user', '-consumed_at']),
            models.Index(fields=['user', 'meal_type']),
        ]
    
    def total_calories(self):
        """Calculate total calories for this entry"""
        return float(self.food.calories) * float(self.servings)
    
    def nutritional_breakdown(self):
        """Get complete nutritional info for this entry"""
        servings = float(self.servings)
        return {
            'calories': round(float(self.food.calories) * servings, 2),
            'protein': round(float(self.food.protein) * servings, 2),
            'carbohydrates': round(float(self.food.carbohydrates) * servings, 2),
            'fat': round(float(self.food.fat) * servings, 2),
            'fiber': round(float(self.food.fiber) * servings, 2),
            'sugar': round(float(self.food.sugar) * servings, 2),
            'sodium': round(float(self.food.sodium) * servings, 2),
        }
    
    def __str__(self):
        return f"{self.user.username} - {self.servings}x {self.food.name} ({self.consumed_at.date()})"


class Exercise(models.Model):
    """Exercise activities for calorie expenditure calculation"""
    
    INTENSITY_CHOICES = [
        ('low', 'Low'),
        ('moderate', 'Moderate'),
        ('high', 'High'),
        ('very_high', 'Very High'),
    ]
    
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=100, help_text="e.g., Cardio, Strength, Sports")
    intensity = models.CharField(max_length=20, choices=INTENSITY_CHOICES, default='moderate')
    met_value = models.DecimalField(max_digits=4, decimal_places=1, help_text="Metabolic Equivalent of Task")
    description = models.TextField(blank=True)
    
    class Meta:
        ordering = ['category', 'name']
    
    def calculate_calories_burned(self, weight_kg, duration_minutes):
        """Calculate calories burned: MET * weight(kg) * duration(hours)"""
        duration_hours = duration_minutes / 60
        return round(float(self.met_value) * weight_kg * duration_hours, 2)
    
    def __str__(self):
        return f"{self.name} (MET: {self.met_value})"


class ExerciseLog(models.Model):
    """User's exercise activity log"""
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='exercise_logs')
    exercise = models.ForeignKey(Exercise, on_delete=models.CASCADE)
    duration = models.IntegerField(help_text="Duration in minutes")
    calories_burned = models.IntegerField(help_text="Calculated calories burned")
    performed_at = models.DateTimeField(default=timezone.now, db_index=True)
    notes = models.TextField(blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-performed_at']
        indexes = [
            models.Index(fields=['user', '-performed_at']),
        ]
    
    def save(self, *args, **kwargs):
        # Auto-calculate calories if not set
        if not self.calories_burned and self.user.current_weight:
            self.calories_burned = int(
                self.exercise.calculate_calories_burned(
                    float(self.user.current_weight),
                    self.duration
                )
            )
        super().save(*args, **kwargs)
    
    def __str__(self):
        return f"{self.user.username} - {self.exercise.name} ({self.duration}min)"


class WeightLog(models.Model):
    """Track user's weight over time"""
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='weight_logs')
    weight = models.DecimalField(max_digits=5, decimal_places=2, help_text="Weight in kg")
    recorded_at = models.DateTimeField(default=timezone.now, db_index=True)
    notes = models.TextField(blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-recorded_at']
        indexes = [
            models.Index(fields=['user', '-recorded_at']),
        ]
    
    def __str__(self):
        return f"{self.user.username} - {self.weight}kg on {self.recorded_at.date()}"


class NutritionTip(models.Model):
    """Tips about foods and weight management"""
    
    CATEGORY_CHOICES = [
        ('weight_loss', 'Weight Loss'),
        ('weight_gain', 'Weight Gain'),
        ('muscle_building', 'Muscle Building'),
        ('general_health', 'General Health'),
        ('meal_prep', 'Meal Preparation'),
        ('food_facts', 'Food Facts'),
    ]
    
    title = models.CharField(max_length=200)
    content = models.TextField()
    category = models.CharField(max_length=50, choices=CATEGORY_CHOICES)
    food_items = models.ManyToManyField(Food, blank=True, related_name='tips')
    is_active = models.BooleanField(default=True)
    priority = models.IntegerField(default=0, help_text="Higher priority tips shown first")
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-priority', '-created_at']
    
    def __str__(self):
        return self.title


class WeeklySummary(models.Model):
    """Automatically generated weekly summary for user tracking"""
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='weekly_summaries')
    week_start = models.DateField(db_index=True)
    week_end = models.DateField()
    
    # Calorie totals
    total_calories_consumed = models.IntegerField(default=0)
    total_calories_burned = models.IntegerField(default=0)
    net_calories = models.IntegerField(default=0)
    average_daily_calories = models.IntegerField(default=0)
    
    # Weight tracking
    starting_weight = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    ending_weight = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    weight_change = models.DecimalField(max_digits=4, decimal_places=2, default=0)
    
    # Activity
    total_exercise_minutes = models.IntegerField(default=0)
    days_logged = models.IntegerField(default=0)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-week_start']
        unique_together = ['user', 'week_start']
        indexes = [
            models.Index(fields=['user', '-week_start']),
        ]
    
    def __str__(self):
        return f"{self.user.username} - Week of {self.week_start}"