from rest_framework import viewsets, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.decorators import api_view, permission_classes
from django.utils import timezone
from django.db.models import Q, Sum, Count
from datetime import datetime, timedelta
from decimal import Decimal
from .services.gemini_service import GeminiNutritionService
from .models import Food, FoodEntry
from django.shortcuts import render

def home(request):
    return render(request, 'tracker/index.html')

from .models import (
    User, Food, FoodEntry, Exercise, ExerciseLog, 
    WeightLog, NutritionTip, WeeklySummary
)
from .serializers import (
    UserSerializer, FoodSerializer, FoodSearchSerializer, 
    FoodEntrySerializer, FoodEntryCreateSerializer,
    ExerciseSerializer, ExerciseLogSerializer, WeightLogSerializer,
    NutritionTipSerializer, WeeklySummarySerializer, DailySummarySerializer
)


class UserViewSet(viewsets.ModelViewSet):
    """User profile management and goal calculations"""
    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        return User.objects.filter(id=self.request.user.id)
    
    @action(detail=False, methods=['get'])
    def me(self, request):
        """Get current user's profile"""
        serializer = self.get_serializer(request.user)
        return Response(serializer.data)
    
    @action(detail=False, methods=['put', 'patch'])
    def update_profile(self, request):
        """Update current user's profile"""
        serializer = self.get_serializer(
            request.user,
            data=request.data,
            partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)
    
    @action(detail=False, methods=['post'])
    def calculate_goals(self, request):
        """Auto-calculate calorie and macro goals based on profile"""
        user = request.user
        
        if not all([user.current_weight, user.height, user.age, user.gender]):
            return Response(
                {'error': 'Please complete your profile (weight, height, age, gender)'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        calorie_goal = user.calculate_calorie_goal()
        
        # Calculate macros (40/30/30 carbs/protein/fat split)
        protein_cals = calorie_goal * 0.30
        carbs_cals = calorie_goal * 0.40
        fat_cals = calorie_goal * 0.30
        
        user.daily_calorie_goal = calorie_goal
        user.daily_protein_goal = int(protein_cals / 4)  # 4 cal/g
        user.daily_carbs_goal = int(carbs_cals / 4)
        user.daily_fat_goal = int(fat_cals / 9)  # 9 cal/g
        user.save()
        
        serializer = self.get_serializer(user)
        return Response(serializer.data)


class FoodViewSet(viewsets.ModelViewSet):
    """Food database with search and lookup capabilities"""
    queryset = Food.objects.all()
    serializer_class = FoodSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'brand', 'category']
    ordering_fields = ['name', 'calories', 'created_at']
    
    def get_queryset(self):
        queryset = Food.objects.all()
        
        # Filter by category
        category = self.request.query_params.get('category')
        if category:
            queryset = queryset.filter(category__icontains=category)
        
        # Show only common foods
        common_only = self.request.query_params.get('common')
        if common_only:
            queryset = queryset.filter(is_common=True)
        
        # Show only verified foods
        verified_only = self.request.query_params.get('verified')
        if verified_only:
            queryset = queryset.filter(is_verified=True)
        
        return queryset
    
    @action(detail=False, methods=['get'])
    def search(self, request):
        """Quick search foods by name or brand"""
        query = request.query_params.get('q', '')
        if len(query) < 2:
            return Response({'results': []})
        
        foods = Food.objects.filter(
            Q(name__icontains=query) | Q(brand__icontains=query)
        ).order_by('-is_common', '-is_verified', 'name')[:20]
        
        serializer = FoodSearchSerializer(foods, many=True)
        return Response({'results': serializer.data})
    
    @action(detail=False, methods=['get'])
    def barcode(self, request):
        """Look up food by barcode"""
        barcode = request.query_params.get('code')
        if not barcode:
            return Response(
                {'error': 'Barcode required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            food = Food.objects.get(barcode=barcode)
            serializer = self.get_serializer(food)
            return Response(serializer.data)
        except Food.DoesNotExist:
            return Response(
                {'error': 'Food not found with this barcode'},
                status=status.HTTP_404_NOT_FOUND
            )
    
    @action(detail=False, methods=['get'])
    def categories(self, request):
        """Get list of all food categories"""
        categories = Food.objects.values_list('category', flat=True).distinct()
        categories = [c for c in categories if c]  # Remove empty strings
        return Response({'categories': sorted(categories)})
    
    @action(detail=False, methods=['get'])
    def common(self, request):
        """Get common/popular foods"""
        foods = Food.objects.filter(is_common=True).order_by('category', 'name')
        serializer = FoodSearchSerializer(foods, many=True)
        return Response({'foods': serializer.data})


class FoodEntryViewSet(viewsets.ModelViewSet):
    """Food entry management - log what you ate"""
    serializer_class = FoodEntrySerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        return FoodEntry.objects.filter(user=self.request.user).select_related('food')
    
    def get_serializer_class(self):
        if self.action == 'create':
            return FoodEntryCreateSerializer
        return FoodEntrySerializer
    
    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
    
    def create(self, request, *args, **kwargs):
        """Create a food entry"""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        # Validate food exists
        food_id = serializer.validated_data.get('food_id')
        try:
            food = Food.objects.get(id=food_id)
        except Food.DoesNotExist:
            return Response(
                {'error': 'Food not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        # Create entry
        entry = FoodEntry.objects.create(
            user=request.user,
            food=food,
            servings=serializer.validated_data.get('servings'),
            meal_type=serializer.validated_data.get('meal_type'),
            consumed_at=serializer.validated_data.get('consumed_at', timezone.now()),
            notes=serializer.validated_data.get('notes', '')
        )
        
        # Return full entry with food details
        response_serializer = FoodEntrySerializer(entry)
        return Response(response_serializer.data, status=status.HTTP_201_CREATED)
    
    @action(detail=False, methods=['get'], permission_classes=[])
    def today(self, request):
        """Get today's food entries"""
        # Handle unauthenticated users with demo account
        if request.user.is_authenticated:
            user = request.user
        else:
            try:
                user = User.objects.get(username='demo_user')
            except User.DoesNotExist:
                return Response({'entries': [], 'summary': {}})
        
        today_start = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
        entries = FoodEntry.objects.filter(user=user, consumed_at__gte=today_start).select_related('food')
        
        serializer = FoodEntrySerializer(entries, many=True)
        
        # Calculate summary
        summary = self._calculate_summary(entries, user)
        
        return Response({
            'entries': serializer.data,
            'summary': summary
        })
    
    @action(detail=False, methods=['get'])
    def by_date(self, request):
        """Get food entries for a specific date"""
        date_str = request.query_params.get('date')
        if not date_str:
            return Response(
                {'error': 'Date parameter required (format: YYYY-MM-DD)'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        except ValueError:
            return Response(
                {'error': 'Invalid date format. Use YYYY-MM-DD'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        entries = self.get_queryset().filter(consumed_at__date=target_date)
        
        serializer = self.get_serializer(entries, many=True)
        summary = self._calculate_summary(entries, request.user)
        
        return Response({
            'date': date_str,
            'entries': serializer.data,
            'summary': summary
        })
    
    @action(detail=False, methods=['get'])
    def by_meal_type(self, request):
        """Get entries filtered by meal type"""
        meal_type = request.query_params.get('meal_type')
        date_str = request.query_params.get('date')
        
        if not meal_type:
            return Response(
                {'error': 'meal_type parameter required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        entries = self.get_queryset().filter(meal_type=meal_type)
        
        if date_str:
            try:
                target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
                entries = entries.filter(consumed_at__date=target_date)
            except ValueError:
                return Response(
                    {'error': 'Invalid date format. Use YYYY-MM-DD'},
                    status=status.HTTP_400_BAD_REQUEST
                )
        
        serializer = self.get_serializer(entries, many=True)
        return Response({'entries': serializer.data})
    
    def _calculate_summary(self, entries, user):
        """Calculate nutritional summary for entries"""
        totals = {
            'calories': 0,
            'protein': 0,
            'carbohydrates': 0,
            'fat': 0,
            'fiber': 0,
            'sugar': 0,
        }
        
        meal_breakdown = {
            'breakfast': 0,
            'lunch': 0,
            'dinner': 0,
            'snack': 0,
        }
        
        for entry in entries:
            nutrition = entry.nutritional_breakdown()
            totals['calories'] += nutrition['calories']
            totals['protein'] += nutrition['protein']
            totals['carbohydrates'] += nutrition['carbohydrates']
            totals['fat'] += nutrition['fat']
            totals['fiber'] += nutrition['fiber']
            totals['sugar'] += nutrition['sugar']
            
            meal_breakdown[entry.meal_type] += nutrition['calories']
        
        return {
            'totals': {k: round(v, 2) for k, v in totals.items()},
            'goal': user.daily_calorie_goal,
            'remaining': round(user.daily_calorie_goal - totals['calories'], 2),
            'meal_breakdown': {k: round(v, 2) for k, v in meal_breakdown.items()},
        }


class ExerciseViewSet(viewsets.ModelViewSet):
    """Exercise database for calorie expenditure calculations"""
    queryset = Exercise.objects.all()
    serializer_class = ExerciseSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'category', 'description']
    ordering_fields = ['name', 'met_value']
    
    def get_queryset(self):
        queryset = Exercise.objects.all()
        
        # Filter by category
        category = self.request.query_params.get('category')
        if category:
            queryset = queryset.filter(category__icontains=category)
        
        # Filter by intensity
        intensity = self.request.query_params.get('intensity')
        if intensity:
            queryset = queryset.filter(intensity=intensity)
        
        return queryset
    
    @action(detail=False, methods=['get'])
    def categories(self, request):
        """Get list of exercise categories"""
        categories = Exercise.objects.values_list('category', flat=True).distinct()
        return Response({'categories': sorted(set(categories))})
    
    @action(detail=True, methods=['post'])
    def calculate_calories(self, request, pk=None):
        """Calculate calories burned for given weight and duration"""
        exercise = self.get_object()
        
        weight = request.data.get('weight_kg')
        duration = request.data.get('duration_minutes')
        
        if not weight or not duration:
            return Response(
                {'error': 'weight_kg and duration_minutes required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            weight = float(weight)
            duration = int(duration)
            calories = exercise.calculate_calories_burned(weight, duration)
            
            return Response({
                'exercise': exercise.name,
                'calories_burned': calories,
                'weight_kg': weight,
                'duration_minutes': duration,
                'met_value': float(exercise.met_value)
            })
        except (ValueError, TypeError):
            return Response(
                {'error': 'Invalid weight or duration value'},
                status=status.HTTP_400_BAD_REQUEST
            )


class ExerciseLogViewSet(viewsets.ModelViewSet):
    """Exercise activity logging"""
    serializer_class = ExerciseLogSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        return ExerciseLog.objects.filter(user=self.request.user).select_related('exercise')
    
    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
    
    @action(detail=False, methods=['get'])
    def today(self, request):
        """Get today's exercise logs"""
        today_start = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
        logs = self.get_queryset().filter(performed_at__gte=today_start)
        
        total_calories = logs.aggregate(total=Sum('calories_burned'))['total'] or 0
        total_minutes = logs.aggregate(total=Sum('duration'))['total'] or 0
        
        serializer = self.get_serializer(logs, many=True)
        return Response({
            'logs': serializer.data,
            'total_calories_burned': total_calories,
            'total_minutes': total_minutes
        })
    
    @action(detail=False, methods=['get'])
    def by_date(self, request):
        """Get exercise logs for a specific date"""
        date_str = request.query_params.get('date')
        if not date_str:
            return Response(
                {'error': 'Date parameter required (format: YYYY-MM-DD)'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        except ValueError:
            return Response(
                {'error': 'Invalid date format. Use YYYY-MM-DD'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        logs = self.get_queryset().filter(performed_at__date=target_date)
        
        total_calories = logs.aggregate(total=Sum('calories_burned'))['total'] or 0
        total_minutes = logs.aggregate(total=Sum('duration'))['total'] or 0
        
        serializer = self.get_serializer(logs, many=True)
        return Response({
            'date': date_str,
            'logs': serializer.data,
            'total_calories_burned': total_calories,
            'total_minutes': total_minutes
        })
    
    @action(detail=False, methods=['get'])
    def weekly_summary(self, request):
        """Get exercise summary for past week"""
        week_ago = timezone.now() - timedelta(days=7)
        logs = self.get_queryset().filter(performed_at__gte=week_ago)
        
        total_calories = logs.aggregate(total=Sum('calories_burned'))['total'] or 0
        total_minutes = logs.aggregate(total=Sum('duration'))['total'] or 0
        days_active = logs.values('performed_at__date').distinct().count()
        
        return Response({
            'total_calories_burned': total_calories,
            'total_minutes': total_minutes,
            'days_active': days_active,
            'average_daily_calories': round(total_calories / 7, 2) if total_calories > 0 else 0
        })


class WeightLogViewSet(viewsets.ModelViewSet):
    """Weight tracking over time"""
    serializer_class = WeightLogSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        return WeightLog.objects.filter(user=self.request.user)
    
    def perform_create(self, serializer):
        weight_log = serializer.save(user=self.request.user)
        # Update user's current weight
        self.request.user.current_weight = weight_log.weight
        self.request.user.save()
    
    @action(detail=False, methods=['get'])
    def trend(self, request):
        """Get weight trend data"""
        days = int(request.query_params.get('days', 30))
        start_date = timezone.now() - timedelta(days=days)
        
        logs = self.get_queryset().filter(
            recorded_at__gte=start_date
        ).order_by('recorded_at')
        
        serializer = self.get_serializer(logs, many=True)
        
        # Calculate trend
        if logs.count() >= 2:
            first_weight = float(logs.first().weight)
            last_weight = float(logs.last().weight)
            change = last_weight - first_weight
            
            if change < -0.5:
                trend = 'losing'
            elif change > 0.5:
                trend = 'gaining'
            else:
                trend = 'maintaining'
        else:
            change = 0
            trend = 'insufficient_data'
        
        return Response({
            'logs': serializer.data,
            'trend': trend,
            'total_change': round(change, 2),
            'days': days,
            'average_weight': round(logs.aggregate(avg=Sum('weight'))['avg'] / logs.count(), 2) if logs.count() > 0 else 0
        })
    
    @action(detail=False, methods=['get'])
    def latest(self, request):
        """Get most recent weight log"""
        log = self.get_queryset().first()
        if not log:
            return Response(
                {'error': 'No weight logs found'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        serializer = self.get_serializer(log)
        return Response(serializer.data)


class NutritionTipViewSet(viewsets.ReadOnlyModelViewSet):
    """Nutrition tips and advice"""
    serializer_class = NutritionTipSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        queryset = NutritionTip.objects.filter(is_active=True)
        
        # Filter by category
        category = self.request.query_params.get('category')
        if category:
            queryset = queryset.filter(category=category)
        
        # Filter by user's goal
        user = self.request.user
        if hasattr(user, 'weight_goal'):
            if user.weight_goal == 'lose':
                queryset = queryset.filter(category__in=['weight_loss', 'general_health', 'food_facts'])
            elif user.weight_goal == 'gain':
                queryset = queryset.filter(category__in=['weight_gain', 'muscle_building', 'general_health'])
        
        return queryset
    
    @action(detail=False, methods=['get'], permission_classes=[])
    def random(self, request):
        """Get random nutrition tips"""
        count = int(request.query_params.get('count', 3))
        tips = NutritionTip.objects.filter(is_active=True).order_by('?')[:count]
        serializer = self.get_serializer(tips, many=True)
        return Response({'tips': serializer.data})
    
    @action(detail=False, methods=['get'])
    def categories(self, request):
        """Get list of tip categories"""
        categories = NutritionTip.objects.filter(is_active=True).values_list('category', flat=True).distinct()
        return Response({'categories': list(set(categories))})


class DashboardViewSet(viewsets.ViewSet):
    """Dashboard with daily/weekly summaries and statistics"""
    permission_classes = [IsAuthenticated]
    
    @action(detail=False, methods=['get'], permission_classes=[])
    def daily_summary(self, request):
        """Get complete daily summary with all nutrition and exercise data"""
        date_str = request.query_params.get('date')
        
        if date_str:
            try:
                target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            except ValueError:
                return Response(
                    {'error': 'Invalid date format. Use YYYY-MM-DD'},
                    status=status.HTTP_400_BAD_REQUEST
                )
        else:
            target_date = timezone.now().date()
        
        # Handle unauthenticated users with demo account
        if request.user.is_authenticated:
            user = request.user
        else:
            try:
                user = User.objects.get(username='demo_user')
            except User.DoesNotExist:
                # Return empty summary for demo
                return Response({
                    'date': target_date,
                    'entries_count': 0,
                    'total_calories_consumed': 0,
                    'total_calories_burned': 0,
                    'net_calories': 0,
                    'calorie_goal': 2000,
                    'calories_remaining': 2000,
                    'protein': 0,
                    'carbohydrates': 0,
                    'fat': 0,
                    'fiber': 0,
                    'sugar': 0,
                    'meal_breakdown': {'breakfast': 0, 'lunch': 0, 'dinner': 0, 'snack': 0}
                })
        
        # Get food entries for the day
        entries = FoodEntry.objects.filter(
            user=user,
            consumed_at__date=target_date
        ).select_related('food')
        
        # Calculate nutrition totals
        totals = {
            'calories': 0, 'protein': 0, 'carbohydrates': 0,
            'fat': 0, 'fiber': 0, 'sugar': 0
        }
        
        meal_breakdown = {
            'breakfast': 0, 'lunch': 0, 'dinner': 0, 'snack': 0
        }
        
        for entry in entries:
            nutrition = entry.nutritional_breakdown()
            totals['calories'] += nutrition['calories']
            totals['protein'] += nutrition['protein']
            totals['carbohydrates'] += nutrition['carbohydrates']
            totals['fat'] += nutrition['fat']
            totals['fiber'] += nutrition['fiber']
            totals['sugar'] += nutrition['sugar']
            meal_breakdown[entry.meal_type] += nutrition['calories']
        
        # Get exercise for the day
        exercises = ExerciseLog.objects.filter(
            user=user,
            performed_at__date=target_date
        )
        total_burned = exercises.aggregate(total=Sum('calories_burned'))['total'] or 0
        
        net_calories = totals['calories'] - total_burned
        
        data = {
            'date': target_date,
            'entries_count': entries.count(),
            'total_calories_consumed': round(totals['calories'], 2),
            'total_calories_burned': total_burned,
            'net_calories': round(net_calories, 2),
            'calorie_goal': user.daily_calorie_goal,
            'calories_remaining': round(user.daily_calorie_goal - net_calories, 2),
            'protein': round(totals['protein'], 2),
            'carbohydrates': round(totals['carbohydrates'], 2),
            'fat': round(totals['fat'], 2),
            'fiber': round(totals['fiber'], 2),
            'sugar': round(totals['sugar'], 2),
            'meal_breakdown': {k: round(v, 2) for k, v in meal_breakdown.items()}
        }
        
        serializer = DailySummarySerializer(data)
        return Response(serializer.data)
    
    @action(detail=False, methods=['get'])
    def weekly_summary(self, request):
        """Get weekly summary with trends"""
        user = request.user
        today = timezone.now().date()
        week_ago = today - timedelta(days=7)
        
        # Get or create weekly summary
        summary, created = WeeklySummary.objects.get_or_create(
            user=user,
            week_start=week_ago,
            defaults={'week_end': today}
        )
        
        # Recalculate if requested or newly created
        if created or request.query_params.get('refresh'):
            # Get all food entries for the week
            entries = FoodEntry.objects.filter(
                user=user,
                consumed_at__date__gte=week_ago,
                consumed_at__date__lte=today
            ).select_related('food')
            
            total_consumed = 0
            for entry in entries:
                total_consumed += entry.total_calories()
            
            # Get all exercises for the week
            exercises = ExerciseLog.objects.filter(
                user=user,
                performed_at__date__gte=week_ago,
                performed_at__date__lte=today
            )
            
            total_burned = exercises.aggregate(total=Sum('calories_burned'))['total'] or 0
            total_minutes = exercises.aggregate(total=Sum('duration'))['total'] or 0
            days_logged = entries.values('consumed_at__date').distinct().count()
            
            # Weight change
            weight_logs = WeightLog.objects.filter(
                user=user,
                recorded_at__date__gte=week_ago,
                recorded_at__date__lte=today
            ).order_by('recorded_at')
            
            starting_weight = weight_logs.first().weight if weight_logs.exists() else None
            ending_weight = weight_logs.last().weight if weight_logs.exists() else None
            weight_change = (float(ending_weight) - float(starting_weight)) if starting_weight and ending_weight else 0
            
            # Update summary
            summary.total_calories_consumed = int(total_consumed)
            summary.total_calories_burned = total_burned
            summary.net_calories = int(total_consumed - total_burned)
            summary.average_daily_calories = int(total_consumed / 7) if days_logged > 0 else 0
            summary.starting_weight = starting_weight
            summary.ending_weight = ending_weight
            summary.weight_change = Decimal(str(weight_change))
            summary.total_exercise_minutes = total_minutes
            summary.days_logged = days_logged
            summary.save()
        
        serializer = WeeklySummarySerializer(summary)
        return Response(serializer.data)
    
    @action(detail=False, methods=['get'])
    def overview(self, request):
        """Get overview with quick stats"""
        user = request.user
        today = timezone.now().date()
        
        # Today's entries count
        today_entries = FoodEntry.objects.filter(
            user=user,
            consumed_at__date=today
        ).count()
        
        # Today's calories
        today_entries_query = FoodEntry.objects.filter(
            user=user,
            consumed_at__date=today
        ).select_related('food')
        
        today_calories = sum(entry.total_calories() for entry in today_entries_query)
        
        # Today's exercise
        today_exercise = ExerciseLog.objects.filter(
            user=user,
            performed_at__date=today
        ).aggregate(total=Sum('calories_burned'))['total'] or 0
        
        # Latest weight
        latest_weight_log = WeightLog.objects.filter(user=user).first()
        latest_weight = float(latest_weight_log.weight) if latest_weight_log else None
        
        # Streak (days logged in a row)
        streak = self._calculate_streak(user)
        
        return Response({
            'today': {
                'entries_count': today_entries,
                'calories_consumed': round(today_calories, 2),
                'calories_burned': today_exercise,
                'net_calories': round(today_calories - today_exercise, 2),
                'goal': user.daily_calorie_goal,
                'remaining': round(user.daily_calorie_goal - (today_calories - today_exercise), 2)
            },
            'profile': {
                'current_weight': float(user.current_weight) if user.current_weight else None,
                'latest_weight': latest_weight,
                'target_weight': float(user.target_weight) if user.target_weight else None,
                'goal': user.weight_goal
            },
            'streak': streak
        })
    
    def _calculate_streak(self, user):
        """Calculate how many consecutive days user has logged food"""
        today = timezone.now().date()
        streak = 0
        current_date = today
        
        for i in range(365):  # Check up to a year
            has_entry = FoodEntry.objects.filter(
                user=user,
                consumed_at__date=current_date
            ).exists()
            
            if has_entry:
                streak += 1
                current_date -= timedelta(days=1)
            else:
                break
        
        return streak

@api_view(['POST'])
@permission_classes([])  # Allow unauthenticated access for demo
def analyze_food_with_ai(request):
    """
    Analyze food using Gemini AI
    
    POST /api/analyze-food/
    {
      "description": "chicken tikka masala with basmati rice",
      "serving_size": "1 plate" (optional)
    }
    """
    
    description = request.data.get('description')
    serving_size = request.data.get('serving_size')
    
    if not description:
        return Response(
            {'error': 'Food description is required'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    # Initialize Gemini service
    gemini_service = GeminiNutritionService()
    
    # Analyze the food
    result = gemini_service.analyze_food(description, serving_size)
    
    if not result['success']:
        return Response(
            {'error': result['error']},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
    
    # Return the analysis
    return Response({
        'analysis': result['data'],
        'can_save': True,
        'message': 'Food analyzed successfully. You can now save this as a food entry.'
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def analyze_and_save_food(request):
    """
    Analyze food with AI and save it to the database
    
    POST /api/analyze-and-save-food/
    {
      "description": "chicken tikka masala with rice",
      "serving_size": "1 plate",
      "save_to_database": true,
      "save_ingredients": false
    }
    """
    
    description = request.data.get('description')
    serving_size = request.data.get('serving_size')
    save_to_db = request.data.get('save_to_database', True)
    save_ingredients = request.data.get('save_ingredients', False)
    
    if not description:
        return Response(
            {'error': 'Food description is required'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    # Initialize Gemini service
    gemini_service = GeminiNutritionService()
    
    # Analyze the food
    result = gemini_service.analyze_food(description, serving_size)
    
    if not result['success']:
        return Response(
            {'error': result['error']},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
    
    data = result['data']
    nutrition = data['total_nutrition']
    
    food_obj = None
    ingredient_objs = []
    
    if save_to_db:
        # Create or get the main food item
        food_obj, created = Food.objects.get_or_create(
            name=data['meal_name'],
            defaults={
                'category': data['category'],
                'serving_size': data['estimated_serving_size'],
                'serving_size_grams': data['estimated_serving_grams'],
                'calories': int(nutrition['calories']),
                'protein': nutrition['protein'],
                'carbohydrates': nutrition['carbohydrates'],
                'fat': nutrition['fat'],
                'fiber': nutrition['fiber'],
                'sugar': nutrition.get('sugar', 0),
                'sodium': nutrition.get('sodium', 0),
                'created_by': request.user,
                'is_verified': False,  # AI-generated, not verified
                'is_common': False
            }
        )
        
        # Optionally save individual ingredients
        if save_ingredients and data.get('ingredients'):
            for ingredient in data['ingredients']:
                ing_obj, ing_created = Food.objects.get_or_create(
                    name=ingredient['name'],
                    defaults={
                        'category': data['category'],
                        'serving_size': ingredient.get('quantity', '100g'),
                        'calories': int(ingredient.get('calories', 0)),
                        'protein': ingredient.get('protein', 0),
                        'carbohydrates': ingredient.get('carbohydrates', 0),
                        'fat': ingredient.get('fat', 0),
                        'fiber': ingredient.get('fiber', 0),
                        'created_by': request.user,
                        'is_verified': False
                    }
                )
                ingredient_objs.append({
                    'id': ing_obj.id,
                    'name': ing_obj.name,
                    'created': ing_created
                })
    
    return Response({
        'analysis': data,
        'food': {
            'id': food_obj.id if food_obj else None,
            'name': food_obj.name if food_obj else data['meal_name'],
            'created': created if food_obj else False,
            'message': 'Food saved to database' if food_obj else 'Food not saved'
        },
        'ingredients': ingredient_objs if save_ingredients else [],
        'message': 'Food analyzed and saved successfully'
    })


@api_view(['POST'])
@permission_classes([])  # Allow unauthenticated access for demo
def quick_log_with_ai(request):
    """
    Analyze food and immediately log it as a food entry
    
    POST /api/quick-log/
    {
      "description": "2 scrambled eggs with toast and butter",
      "meal_type": "breakfast",
      "consumed_at": "2025-10-24T08:00:00Z" (optional, defaults to now)
    }
    """
    
    description = request.data.get('description')
    meal_type = request.data.get('meal_type', 'snack')
    consumed_at = request.data.get('consumed_at', timezone.now())
    
    if not description:
        return Response(
            {'error': 'Food description is required'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    if meal_type not in ['breakfast', 'lunch', 'dinner', 'snack']:
        return Response(
            {'error': 'Invalid meal_type. Must be: breakfast, lunch, dinner, or snack'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    # Get or create demo user for unauthenticated requests
    if request.user.is_authenticated:
        user = request.user
    else:
        # Use or create a demo user
        user, _ = User.objects.get_or_create(
            username='demo_user',
            defaults={
                'email': 'demo@example.com',
                'daily_calorie_goal': 2000,
                'is_active': True
            }
        )
    
    # Initialize Gemini service
    gemini_service = GeminiNutritionService()
    
    # Analyze the food
    result = gemini_service.analyze_food(description)
    
    if not result['success']:
        return Response(
            {'error': result['error']},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
    
    data = result['data']
    nutrition = data['total_nutrition']
    
    # Create or get the food item
    food_obj, created = Food.objects.get_or_create(
        name=data['meal_name'],
        defaults={
            'category': data['category'],
            'serving_size': data['estimated_serving_size'],
            'serving_size_grams': data['estimated_serving_grams'],
            'calories': int(nutrition['calories']),
            'protein': nutrition['protein'],
            'carbohydrates': nutrition['carbohydrates'],
            'fat': nutrition['fat'],
            'fiber': nutrition['fiber'],
            'sugar': nutrition.get('sugar', 0),
            'sodium': nutrition.get('sodium', 0),
            'created_by': user,
            'is_verified': False
        }
    )
    
    # Create food entry
    entry = FoodEntry.objects.create(
        user=user,
        food=food_obj,
        servings=1,  # AI analysis is for 1 serving
        meal_type=meal_type,
        consumed_at=consumed_at,
        notes=f"AI-analyzed: {description}"
    )
    
    return Response({
        'success': True,
        'entry': {
            'id': entry.id,
            'food_name': food_obj.name,
            'meal_type': entry.meal_type,
            'consumed_at': entry.consumed_at,
            'total_calories': entry.total_calories(),
            'nutrition': entry.nutritional_breakdown()
        },
        'analysis': data,
        'message': 'Food analyzed and logged successfully'
    }, status=status.HTTP_201_CREATED)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def batch_analyze_foods(request):
    """
    Analyze multiple foods at once
    
    POST /api/batch-analyze/
    {
      "foods": [
        "oatmeal with banana and honey",
        "grilled chicken salad",
        "protein shake"
      ]
    }
    """
    
    foods = request.data.get('foods', [])
    
    if not foods or not isinstance(foods, list):
        return Response(
            {'error': 'foods must be a non-empty array'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    if len(foods) > 10:
        return Response(
            {'error': 'Maximum 10 foods can be analyzed at once'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    # Initialize Gemini service
    gemini_service = GeminiNutritionService()
    
    # Analyze all foods
    results = gemini_service.analyze_batch(foods)
    
    return Response({
        'results': results,
        'total': len(results),
        'successful': sum(1 for r in results if r['success']),
        'failed': sum(1 for r in results if not r['success'])
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_ingredient_alternatives(request):
    """
    Get healthier alternatives for an ingredient
    
    GET /api/ingredient-alternatives/?ingredient=white rice
    """
    
    ingredient = request.query_params.get('ingredient')
    
    if not ingredient:
        return Response(
            {'error': 'ingredient parameter is required'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    # Initialize Gemini service
    gemini_service = GeminiNutritionService()
    
    # Get alternatives
    alternatives = gemini_service.get_ingredient_alternatives(ingredient)
    
    return Response({
        'ingredient': ingredient,
        'alternatives': alternatives
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def analyze_meal_photo(request):
    """
    Future endpoint for analyzing food from photos
    (Requires Gemini Pro Vision model)
    
    POST /api/analyze-photo/
    multipart/form-data with image file
    """
    
    return Response({
        'error': 'Photo analysis not yet implemented',
        'message': 'This feature requires Gemini Pro Vision and will be available soon'
    }, status=status.HTTP_501_NOT_IMPLEMENTED)
