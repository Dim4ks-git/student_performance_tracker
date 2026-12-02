package com.agile.studentapp;

import static org.junit.Assert.*;

import javafx.scene.control.ComboBox;
import javafx.scene.control.Spinner;
import org.junit.Test;

public class StudentControllerTest {

    @Test
    public void testSpinner() {
        Spinner<Integer> spinner = new Spinner<>(14, 21, 16);
        assertEquals(16, (int) spinner.getValue());
    }

}
