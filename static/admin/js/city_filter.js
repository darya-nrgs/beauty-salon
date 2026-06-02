// static/admin/js/city_filter.js
django.jQuery(document).ready(function() {
    function filterCities() {
        var provinceId = django.jQuery("#id_province").val();
        var cityField = django.jQuery("#id_city");
        
        if (provinceId) {
            django.jQuery.ajax({
                url: '/api/salons/cities/?province=' + provinceId,
                type: 'GET',
                success: function(data) {
                    cityField.empty();
                    cityField.append('<option value="">---------</option>');
                    django.jQuery.each(data, function(index, city) {
                        cityField.append('<option value="' + city.id + '">' + city.name + '</option>');
                    });
                }
            });
        } else {
            cityField.empty();
            cityField.append('<option value="">ابتدا استان را انتخاب کنید</option>');
        }
    }
    
    django.jQuery("#id_province").change(filterCities);
    filterCities();
});